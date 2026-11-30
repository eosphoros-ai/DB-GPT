"""Shared file and session handling for remote Python and Shell runtimes."""

import asyncio
import base64
import hashlib
import json
import logging
import os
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
_MAX_ARTIFACT_BYTES = 50 * 1024 * 1024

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

_LIST_FILES = """import hashlib, json, os, stat, sys
root, staging = sys.argv[1:]
files = {}
for directory, dirs, names in os.walk(root):
    if directory == root and staging in dirs:
        dirs.remove(staging)
    for name in names:
        path = os.path.join(directory, name)
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode):
            continue
        digest = hashlib.sha256()
        with open(path, "rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
        files[os.path.relpath(path, root)] = digest.hexdigest()
print(json.dumps(files))
"""


def _atomic_write(root: Path, relative: PurePosixPath, data: bytes) -> None:
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("Invalid sandbox artifact path")
    if any("\\" in part or ":" in part for part in relative.parts):
        raise ValueError("Invalid sandbox artifact name")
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

    async def execute(self, code: str) -> ExecutionResult:
        if not self.is_active:
            raise RuntimeError("Sandbox session is not running")
        self.update_last_accessed()
        try:
            executable = _COMMANDS[self.config.language]
            source = str(self._staging / "code")
            await self.write_file(source, code.encode("utf-8"))
            result = await self.run_command(
                [executable, source], self.config.timeout, self._environment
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
            ],
            60,
        )
        if result.status != ExecutionStatus.SUCCESS:
            raise RuntimeError(result.error or "Cannot list sandbox artifacts")
        destination = self._host_dir.resolve()
        for name, digest in json.loads(result.output).items():
            relative = PurePosixPath(name)
            if self._original_files.get(name) != digest:
                data = await self.read_file(
                    str(_WORKSPACE / relative), _MAX_ARTIFACT_BYTES
                )
                await asyncio.to_thread(_atomic_write, destination, relative, data)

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
