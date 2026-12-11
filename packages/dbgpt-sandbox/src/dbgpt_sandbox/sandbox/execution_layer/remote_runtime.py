"""Shared file and session handling for remote Python and Shell runtimes."""

import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import tempfile
import time
import uuid
from abc import abstractmethod
from pathlib import Path, PurePosixPath

from ..config import MAX_FILE_SIZE, WORKING_DIR
from ..display_layer.display_layer import DisplayResult
from .base import ExecutionResult, ExecutionStatus, SandboxRuntime, SandboxSession

logger = logging.getLogger(__name__)
_COMMANDS = {"python": "python3", "bash": "bash", "shell": "bash"}
_WORKSPACE = PurePosixPath(WORKING_DIR)
COMMAND_OUTPUT_LIMIT = 1024 * 1024
_MAX_ARTIFACT_BYTES = 50 * 1024 * 1024
_MAX_ARTIFACT_COUNT = 1000
_MAX_TOTAL_ARTIFACT_BYTES = 256 * 1024 * 1024
_MAX_MANIFEST_FILES = 4096

# The remote command owns the deadline and bounds both streams before they
# reach the provider. Exit codes 124 and 125 are reserved for this wrapper.
_RUN_COMMAND = """import os, selectors, signal, subprocess, sys, time
timeout, limit = map(int, sys.argv[1:3])
deadline = time.monotonic() + timeout
with subprocess.Popen(
    sys.argv[3:], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
    stderr=subprocess.PIPE, start_new_session=True,
) as process, selectors.DefaultSelector() as streams:
    streams.register(process.stdout, selectors.EVENT_READ, sys.stdout.buffer)
    streams.register(process.stderr, selectors.EVENT_READ, sys.stderr.buffer)
    remaining = limit
    try:
        while streams.get_map():
            delay = deadline - time.monotonic()
            if delay <= 0:
                raise subprocess.TimeoutExpired(process.args, timeout)
            for key, _ in streams.select(delay):
                data = os.read(key.fd, min(65536, remaining + 1))
                if not data:
                    streams.unregister(key.fileobj)
                    continue
                if len(data) > remaining:
                    key.data.write(data[:remaining])
                    sys.exit(125)
                key.data.write(data)
                key.data.flush()
                remaining -= len(data)
        code = process.wait(timeout=max(0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=2)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            pass
        sys.exit(124)
    finally:
        # Stop the command group even if the direct child has already exited.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
if code in (124, 125):
    sys.exit(1)
sys.exit(128 - code if code < 0 else code)
"""


def command_args(argv, timeout: int) -> list[str]:
    return [
        "python3",
        "-I",
        "-c",
        _RUN_COMMAND,
        str(timeout),
        str(COMMAND_OUTPUT_LIMIT),
        *argv,
    ]


def command_result(
    code: int, stdout: str, stderr: str, started: float
) -> ExecutionResult:
    status = ExecutionStatus.SUCCESS if code == 0 else ExecutionStatus.ERROR
    if code == 124:
        status = ExecutionStatus.TIMEOUT
    elif code == 125:
        status = ExecutionStatus.RESOURCE_LIMIT
        stderr += "\nSandbox command exceeded the output limit"
    return ExecutionResult(
        status,
        stdout,
        stderr.strip() if code == 125 else stderr,
        execution_time=time.monotonic() - started,
        exit_code=code,
    )


# File transfers and artifact collection only accept regular files. A remote
# process may replace a directory with a symlink after executing user code.
CHECK_FILE = """from pathlib import Path
import sys
path = Path(sys.argv[1])
resolved = path.resolve()
resolved.relative_to(sys.argv[2])
if path != resolved:
    raise ValueError("Workspace file cannot be a symlink")
"""

READ_FILE = """import os, stat, sys
from pathlib import PurePosixPath
path, root, limit, encoding = sys.argv[1:]
relative = PurePosixPath(path).relative_to(root)
if not relative.parts or ".." in relative.parts:
    raise ValueError("Invalid sandbox file path")
directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
directory = os.open(root, directory_flags)
try:
    for part in relative.parts[:-1]:
        child = os.open(part, directory_flags, dir_fd=directory)
        os.close(directory)
        directory = child
    fd = os.open(
        relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
    )
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Expected a regular file")
        if info.st_size > int(limit):
            raise ValueError("Sandbox file exceeds size limit")
        data = source.read(int(limit) + 1)
finally:
    os.close(directory)
if len(data) > int(limit):
    raise ValueError("Sandbox file exceeds size limit")
if encoding == "base64":
    import base64
    data = base64.b64encode(data)
sys.stdout.buffer.write(data)
"""


def transfer_timeout(size: int) -> int:
    return 30 + size // (512 * 1024)


_LIST_FILES = """import hashlib, json, os, stat, sys
root, staging, count_limit, output_limit = sys.argv[1:]
files = {}
for directory, dirs, names in os.walk(root):
    if directory == root and staging in dirs:
        dirs.remove(staging)
    for name in names:
        path = os.path.join(directory, name)
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode):
            continue
        if len(files) >= int(count_limit):
            sys.exit("Sandbox workspace contains too many files to list")
        digest = hashlib.sha256()
        with open(path, "rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
        files[os.path.relpath(path, root)] = digest.hexdigest()
manifest = json.dumps(files)
if len(manifest) >= int(output_limit):
    sys.exit("Sandbox artifact manifest exceeds size limit")
print(manifest)
"""


def _validate_artifact_path(relative: PurePosixPath) -> None:
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("Invalid sandbox artifact path")
    if any("\\" in part or ":" in part for part in relative.parts):
        raise ValueError("Invalid sandbox artifact name")


def _map_shell_skills_path(code: str, skills: str, mapped_skills: str) -> str:
    separators = r"\s;|&()<>"
    # Match a literal path at a word boundary, preserving the surrounding quotes.
    pattern = (
        rf"(?<![^{separators}=])(?P<quote>['\"])?{re.escape(skills)}"
        rf"(?=/|(?(quote)(?P=quote))(?=[/{separators}]|$))"
    )
    return re.sub(pattern, lambda match: (match["quote"] or "") + mapped_skills, code)


def _atomic_write(root: Path, relative: PurePosixPath, data: bytes) -> None:
    _validate_artifact_path(relative)
    target = root.joinpath(*relative.parts)
    if target.resolve() != target:
        raise ValueError("Sandbox artifact destination must not be a symlink")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class RemoteSandboxSession(SandboxSession):
    """Run Python/Shell and synchronize the existing host-side tool workspace."""

    def __init__(self, session_id, config, runtime):
        super().__init__(session_id, config)
        self.runtime = runtime
        self._host_dir = (
            Path(config.host_working_dir).absolute()
            if config.host_working_dir
            else None
        )
        self._staging = _WORKSPACE / (".dbgpt-" + uuid.uuid4().hex)
        self._inputs: dict[Path, PurePosixPath] = {}
        self._original_files: dict[str, str] = {}
        self._environment = dict(config.environment_vars)

    @abstractmethod
    async def run_command(self, argv, timeout, env=None) -> ExecutionResult:
        """Run a program in the sandbox workspace."""

    @abstractmethod
    async def read_file(self, path: str, max_bytes: int) -> bytes:
        """Read a regular file under the remote workspace."""

    @abstractmethod
    async def write_file(self, path: str, content: bytes) -> None:
        """Write a file under the remote workspace."""

    def _mapped_path(self, path: str) -> str:
        if not Path(path).is_absolute():
            return path
        source = Path(path).absolute()
        if self._host_dir and source.is_relative_to(self._host_dir):
            return str(_WORKSPACE.joinpath(*source.relative_to(self._host_dir).parts))
        for host, remote in self._inputs.items():
            if source.is_relative_to(host):
                return str(remote.joinpath(*source.relative_to(host).parts))
        return path

    async def _upload_source(self, source: Path, destination: PurePosixPath) -> None:
        if source.is_symlink():
            raise ValueError(f"Sandbox input must not be a symlink: {source}")
        if source.is_dir():
            for directory, subdirectories, names in os.walk(source):
                root = Path(directory)
                subdirectories[:] = [
                    name for name in subdirectories if not (root / name).is_symlink()
                ]
                files = [
                    root / name
                    for name in names
                    if not (root / name).is_symlink() and (root / name).is_file()
                ]
                if not files and not subdirectories:
                    await self._make_directory(
                        destination.joinpath(*root.relative_to(source).parts)
                    )
                for file in files:
                    relative = file.relative_to(source)
                    await self._upload_file(file, destination.joinpath(*relative.parts))
        elif source.is_file():
            await self._upload_file(source, destination)
        else:
            raise FileNotFoundError(f"Sandbox input is not a regular file: {source}")

    async def _upload_file(self, source: Path, destination: PurePosixPath) -> None:
        data = await asyncio.to_thread(source.read_bytes)
        await self.write_file(str(destination), data)
        if not destination.is_relative_to(self._staging):
            self._original_files[destination.relative_to(_WORKSPACE).as_posix()] = (
                hashlib.sha256(data).hexdigest()
            )

    async def _make_directory(self, path: PurePosixPath) -> None:
        initialized = await self.run_command(["mkdir", "-p", "--", str(path)], 10)
        if initialized.status != ExecutionStatus.SUCCESS:
            raise RuntimeError(
                initialized.error or "Cannot initialize sandbox workspace"
            )

    async def prepare_workspace(self) -> None:
        """Upload the workspace, explicit inputs, and the translated file manifest."""
        await self._make_directory(self._staging)
        if self._host_dir is None:
            return
        await self._upload_source(self._host_dir, _WORKSPACE)
        for path in self.config.input_files:
            source = Path(path).absolute()
            if source.is_relative_to(self._host_dir) or source in self._inputs:
                continue
            remote = self._staging / str(len(self._inputs)) / source.name
            await self._upload_source(source, remote)
            self._inputs[source] = remote
        self._environment = {
            key: self._mapped_path(value) for key, value in self._environment.items()
        }
        if manifest := self.config.environment_vars.get("FILES_JSON"):
            paths = json.loads(Path(manifest).read_text(encoding="utf-8"))
            remote = str(self._staging / "files.json")
            await self.write_file(
                remote,
                json.dumps(
                    {key: self._mapped_path(value) for key, value in paths.items()},
                    ensure_ascii=False,
                ).encode("utf-8"),
            )
            self._environment["FILES_JSON"] = remote
        if skills := self.config.environment_vars.get("SKILLS_DIR"):
            mapped_skills = self._mapped_path(skills)
            if mapped_skills != skills:
                initialized = await self.run_command(
                    [
                        "python3",
                        "-c",
                        "import os, sys; "
                        "os.path.lexists(sys.argv[2]) or "
                        "os.symlink(sys.argv[1], sys.argv[2])",
                        mapped_skills,
                        str(_WORKSPACE / "skills"),
                    ],
                    10,
                )
                if initialized.status != ExecutionStatus.SUCCESS:
                    raise RuntimeError(
                        initialized.error or "Cannot link sandbox skills"
                    )

    async def execute(self, code: str) -> ExecutionResult:
        if not self.is_active:
            raise RuntimeError("Sandbox session is not running")
        self.update_last_accessed()
        try:
            executable = _COMMANDS[self.config.language]
            source = str(self._staging / "code")
            environment = dict(self._environment)
            if executable == "python3":
                python_path = environment.get("PYTHONPATH")
                environment["PYTHONPATH"] = (
                    f"{WORKING_DIR}:{python_path}" if python_path else WORKING_DIR
                )
            elif (skills := self.config.environment_vars.get("SKILLS_DIR")) and (
                mapped_skills := environment.get("SKILLS_DIR")
            ) != skills:
                code = _map_shell_skills_path(code, skills, mapped_skills)
            await self.write_file(source, code.encode("utf-8"))
            result = await self.run_command(
                [executable, source], self.config.timeout, environment
            )
        except asyncio.CancelledError:
            await self.stop()
            raise
        if self._host_dir:
            prefix = f"{self._host_dir.as_posix()}/"
            result.output = result.output.replace(WORKING_DIR + "/", prefix)
            result.error = result.error.replace(WORKING_DIR + "/", prefix)
        return result

    async def collect_artifacts(self) -> None:
        if not self._host_dir:
            return
        result = await self.run_command(
            [
                "python3",
                "-c",
                _LIST_FILES,
                WORKING_DIR,
                self._staging.name,
                str(_MAX_MANIFEST_FILES),
                str(COMMAND_OUTPUT_LIMIT),
            ],
            60,
        )
        if result.status != ExecutionStatus.SUCCESS:
            raise RuntimeError(result.error or "Cannot list sandbox artifacts")
        destination = self._host_dir.resolve()
        if len(result.output) > COMMAND_OUTPUT_LIMIT:
            raise RuntimeError("Sandbox artifact manifest exceeds size limit")
        manifest = json.loads(result.output)
        if not isinstance(manifest, dict) or len(manifest) > _MAX_MANIFEST_FILES:
            raise RuntimeError("Invalid sandbox artifact manifest")
        changed = [
            name
            for name, digest in manifest.items()
            if self._original_files.get(name) != digest
        ]
        if len(changed) > _MAX_ARTIFACT_COUNT:
            raise RuntimeError("Too many sandbox artifacts")
        remaining = _MAX_TOTAL_ARTIFACT_BYTES
        failures = []
        for name in changed:
            relative = PurePosixPath(name)
            try:
                _validate_artifact_path(relative)
                if relative.parts[0] == self._staging.name:
                    raise ValueError("Invalid sandbox artifact path")
                budget = min(_MAX_ARTIFACT_BYTES, remaining)
                data = await self.read_file(str(_WORKSPACE / relative), budget)
                if len(data) > budget:
                    raise ValueError("Sandbox artifact exceeds size limit")
                remaining -= len(data)
                await asyncio.to_thread(_atomic_write, destination, relative, data)
            except (OSError, RuntimeError, ValueError) as exc:
                failures.append(f"{name!r}: {exc}")
        if failures:
            raise RuntimeError("\n".join(failures))

    async def get_file_content(self, filename: str) -> DisplayResult:
        relative = PurePosixPath(filename)
        try:
            if relative.is_absolute():
                relative = relative.relative_to(_WORKSPACE)
            if (
                not relative.parts
                or ".." in relative.parts
                or relative.parts[0] == self._staging.name
            ):
                raise ValueError("File is outside the sandbox workspace")
            content = await self.read_file(str(_WORKSPACE / relative), MAX_FILE_SIZE)
        except (RuntimeError, ValueError) as exc:
            return DisplayResult("error", "", str(exc), 0, 1)
        return DisplayResult(
            "success",
            base64.b64encode(content).decode("ascii"),
            "",
            0,
            0,
            files=[filename],
        )


class RemoteSandboxRuntime(SandboxRuntime):
    def __init__(self, runtime_id, session_type):
        super().__init__(runtime_id)
        self._session_type = session_type
        self._starting: set[str] = set()
        self.lifetime = int(os.environ.get("SANDBOX_SESSION_TIMEOUT", "3600"))
        if self.lifetime <= 0:
            raise ValueError("SANDBOX_SESSION_TIMEOUT must be positive")

    async def create_session(self, session_id, config):
        if not self.supports_language(config.language):
            raise ValueError(f"{self.runtime_id} does not support {config.language}")
        if session_id in self.sessions or session_id in self._starting:
            raise ValueError(f"Sandbox session already exists: {session_id}")
        session = self._session_type(session_id, config, self)
        self._starting.add(session_id)
        try:
            await session.start()
            await session.prepare_workspace()
        except (Exception, asyncio.CancelledError):
            try:
                await session.stop()
            except Exception:
                logger.warning(
                    "Failed to clean up sandbox %s", session_id, exc_info=True
                )
            raise
        finally:
            self._starting.remove(session_id)
        self.sessions[session_id] = session
        return session

    async def destroy_session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None or not await session.stop():
            return False
        self.sessions.pop(session_id, None)
        return True

    async def list_sessions(self):
        return list(self.sessions)

    async def get_session(self, session_id):
        return self.sessions.get(session_id)

    async def cleanup_expired_sessions(self, max_idle_time=3600):
        cutoff = time.time() - max_idle_time
        expired = [
            key
            for key, session in self.sessions.items()
            if session.last_accessed < cutoff
        ]
        count = 0
        for session_id in expired:
            count += await self.destroy_session(session_id)
        return count

    def supports_language(self, language):
        return language in _COMMANDS
