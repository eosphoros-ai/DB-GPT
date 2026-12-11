"""Provision Python/Shell sandboxes through the native CubeSandbox SDK."""

import asyncio
import base64
import os
import shlex
import time
from urllib.request import urlopen

from ..config import WORKING_DIR
from .base import ExecutionResult, ExecutionStatus
from .remote_runtime import (
    CHECK_FILE,
    READ_FILE,
    RemoteSandboxRuntime,
    RemoteSandboxSession,
    command_args,
    command_result,
    transfer_timeout,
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
                allow_internet_access=(
                    self.runtime.allow_internet and not self.config.network_disabled
                ),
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
            try:
                await asyncio.to_thread(self.sandbox.kill)
            except self.runtime.not_found_error:
                # An expired sandbox has already been deleted by the provider.
                pass
            try:
                await asyncio.to_thread(self.sandbox.close)
            finally:
                self.sandbox = None
                self._is_active = False
        self._is_active = False
        return True

    async def get_status(self) -> dict:
        return {
            "session_id": self.session_id,
            "sandbox_id": self.sandbox.sandbox_id,
            "running": await asyncio.to_thread(self.sandbox.is_running),
        }

    async def _run(self, argv, timeout, env=None):
        return await asyncio.to_thread(
            self.sandbox.commands.run,
            shlex.join(argv),
            cwd=WORKING_DIR,
            envs=env,
            user="root",
            timeout=timeout,
        )

    async def run_command(self, argv, timeout, env=None) -> ExecutionResult:
        from httpx import TimeoutException

        started = time.monotonic()
        try:
            result = await self._run(command_args(argv, timeout), timeout + 5, env)
        except TimeoutException:
            return command_result(124, "", "CubeSandbox command timed out", started)
        return command_result(result.exit_code, result.stdout, result.stderr, started)

    async def read_file(self, path: str, max_bytes: int) -> bytes:
        from httpx import TimeoutException, TransportError

        timeout = transfer_timeout(max_bytes)
        try:
            result = await self._run(
                [
                    "timeout",
                    "-k",
                    "2",
                    str(timeout),
                    "python3",
                    "-c",
                    READ_FILE,
                    path,
                    WORKING_DIR,
                    str(max_bytes),
                    "base64",
                ],
                timeout + 5,
            )
        except TimeoutException as exc:
            raise RuntimeError("CubeSandbox file read timed out") from exc
        except TransportError as exc:
            raise RuntimeError(f"CubeSandbox file read failed: {exc}") from exc
        if result.exit_code:
            raise RuntimeError(result.stderr or "CubeSandbox file read failed")
        if len(result.stdout) > ((max_bytes + 2) // 3) * 4:
            raise ValueError("Sandbox file exceeds size limit")
        content = base64.b64decode(result.stdout, validate=True)
        if len(content) > max_bytes:
            raise ValueError("Sandbox file exceeds size limit")
        return content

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
            from cubesandbox import Config, Sandbox, SandboxNotFoundError
        except ImportError as exc:
            raise RuntimeError(
                "Install dbgpt-sandbox[cubesandbox] to use CubeSandbox"
            ) from exc
        self.sdk = Sandbox
        self.not_found_error = SandboxNotFoundError
        self.allow_internet = os.environ.get("SANDBOX_CUBE_ALLOW_INTERNET") == "1"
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
