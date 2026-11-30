"""Provision Python/Shell sandboxes through the native CubeSandbox SDK."""

import asyncio
import os
import shlex
import time
from urllib.request import urlopen

from ..config import WORKING_DIR
from .base import ExecutionResult, ExecutionStatus
from .remote_runtime import CHECK_FILE, RemoteSandboxRuntime, RemoteSandboxSession

_READ_CHECK = (
    CHECK_FILE
    + """
if not path.is_file() or path.stat().st_size > int(sys.argv[3]):
    raise ValueError("Expected a regular file within the size limit")
"""
)

_WRITE_CHECK = (
    CHECK_FILE
    + """
path.parent.mkdir(parents=True, exist_ok=True)
"""
)


class CubeSandboxSession(RemoteSandboxSession):
    def __init__(self, session_id, config, runtime):
        super().__init__(session_id, config, runtime)
        self.sandbox = None

    async def start(self) -> bool:
        creating = asyncio.create_task(
            asyncio.to_thread(
                self.runtime.sdk.create,
                template=self.runtime.template,
                timeout=self.runtime.lifetime,
                allow_internet_access=not self.config.network_disabled,
                network={"allow_public_traffic": False},
                config=self.runtime.sdk_config,
            )
        )
        try:
            self.sandbox = await asyncio.shield(creating)
        except asyncio.CancelledError:
            self.sandbox = await creating
            raise

        if not self.sandbox.traffic_access_token:
            raise RuntimeError("CubeSandbox did not issue a private traffic token")
        result = await asyncio.to_thread(
            self.sandbox.commands.run,
            f"mkdir -p -- {WORKING_DIR}",
            user="root",
            timeout=10,
        )
        if result.exit_code:
            raise RuntimeError(
                result.stderr or "Cannot initialize CubeSandbox workspace"
            )
        self._is_active = True
        return True

    async def stop(self) -> bool:
        if self.sandbox is not None:
            await asyncio.to_thread(self.sandbox.kill)
            await asyncio.to_thread(self.sandbox.close)
            self.sandbox = None
        self._is_active = False
        return True

    async def get_status(self) -> dict:
        return {
            "session_id": self.session_id,
            "sandbox_id": self.sandbox.sandbox_id,
            "running": await asyncio.to_thread(self.sandbox.is_running),
        }

    async def run_command(self, argv, timeout, env=None) -> ExecutionResult:
        from httpx import TimeoutException

        started = time.monotonic()
        try:
            result = await asyncio.to_thread(
                self.sandbox.commands.run,
                shlex.join(["timeout", "-k", "2", str(timeout), *argv]),
                cwd=WORKING_DIR,
                envs=env,
                user="root",
                timeout=timeout + 5,
            )
        except TimeoutException:
            return ExecutionResult(
                ExecutionStatus.TIMEOUT,
                error="CubeSandbox command timed out",
                exit_code=124,
            )
        status = (
            ExecutionStatus.SUCCESS if result.exit_code == 0 else ExecutionStatus.ERROR
        )
        if result.exit_code == 124:
            status = ExecutionStatus.TIMEOUT
        return ExecutionResult(
            status,
            result.stdout,
            result.stderr,
            execution_time=time.monotonic() - started,
            exit_code=result.exit_code,
        )

    async def read_file(self, path: str, max_bytes: int) -> bytes:
        checked = await self.run_command(
            ["python3", "-c", _READ_CHECK, path, WORKING_DIR, str(max_bytes)], 10
        )
        if checked.status != ExecutionStatus.SUCCESS:
            raise RuntimeError(checked.error)
        content = await asyncio.to_thread(
            self.sandbox.files.read, path, format="bytes", user="root"
        )
        if len(content) > max_bytes:
            raise ValueError("Sandbox file exceeds size limit")
        return bytes(content)

    async def write_file(self, path: str, content: bytes) -> None:
        checked = await self.run_command(
            ["python3", "-c", _WRITE_CHECK, path, WORKING_DIR], 10
        )
        if checked.status != ExecutionStatus.SUCCESS:
            raise RuntimeError(checked.error)
        await asyncio.to_thread(self.sandbox.files.write, path, content, user="root")


class CubeSandboxRuntime(RemoteSandboxRuntime):
    def __init__(self):
        super().__init__("cubesandbox", CubeSandboxSession)
        try:
            from cubesandbox import Config, Sandbox
        except ImportError as exc:
            raise RuntimeError(
                "Install dbgpt-sandbox[cubesandbox] to use CubeSandbox"
            ) from exc
        self.sdk = Sandbox
        self.template = os.environ["CUBE_TEMPLATE_ID"]
        self.sdk_config = Config(
            api_url=os.environ["CUBE_API_URL"],
            api_key=os.environ["CUBE_API_KEY"],
            request_timeout=60,
        )

    async def health_check(self) -> dict:
        def probe():
            with urlopen(self.sdk_config.api_url + "/health", timeout=5) as response:
                return response.status == 200

        return {"runtime": self.runtime_id, "healthy": await asyncio.to_thread(probe)}
