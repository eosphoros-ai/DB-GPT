"""Provision Python/Shell sandboxes as Kubernetes Pods."""

import asyncio
import json
import os
import shutil
import time
import uuid

from ..config import SANDBOX_AGENT_IMAGE, WORKING_DIR
from .base import ExecutionResult, ExecutionStatus
from .remote_runtime import CHECK_FILE, RemoteSandboxRuntime, RemoteSandboxSession

_READ = (
    CHECK_FILE
    + """
if not path.is_file():
    raise ValueError("Expected a regular file")
with path.open("rb") as source:
    data = source.read(int(sys.argv[3]) + 1)
if len(data) > int(sys.argv[3]):
    raise ValueError("Sandbox file exceeds size limit")
sys.stdout.buffer.write(data)
"""
)

_WRITE = (
    CHECK_FILE
    + """
import shutil
path.parent.mkdir(parents=True, exist_ok=True)
with path.open("wb") as target:
    shutil.copyfileobj(sys.stdin.buffer, target)
"""
)


class KubernetesSandboxSession(RemoteSandboxSession):
    def __init__(self, session_id, config, runtime):
        super().__init__(session_id, config, runtime)
        self.pod_name = "dbgpt-" + uuid.uuid4().hex
        self._create_attempted = False

    async def start(self) -> bool:
        if self.config.network_disabled:
            raise ValueError("Use Kubernetes NetworkPolicy to restrict sandbox egress")
        pod = {
            "apiVersion": "v1",
            "kind": "Pod",
            "metadata": {
                "name": self.pod_name,
                "labels": {"app.kubernetes.io/managed-by": "dbgpt-sandbox"},
            },
            "spec": {
                "restartPolicy": "Never",
                "automountServiceAccountToken": False,
                "activeDeadlineSeconds": self.runtime.lifetime,
                "terminationGracePeriodSeconds": 1,
                "securityContext": {
                    "runAsNonRoot": True,
                    "runAsUser": 1000,
                    "runAsGroup": 1000,
                    "fsGroup": 1000,
                    "seccompProfile": {"type": "RuntimeDefault"},
                },
                "volumes": [{"name": "workspace", "emptyDir": {}}],
                "containers": [
                    {
                        "name": "sandbox",
                        "image": self.runtime.image
                        or self.config.image
                        or SANDBOX_AGENT_IMAGE,
                        "command": ["sleep", "infinity"],
                        "workingDir": WORKING_DIR,
                        "env": [{"name": "HOME", "value": "/tmp"}],
                        "volumeMounts": [
                            {"name": "workspace", "mountPath": WORKING_DIR}
                        ],
                        "resources": {
                            "limits": {
                                "cpu": str(self.config.max_cpus),
                                "memory": str(self.config.max_memory),
                            }
                        },
                        "securityContext": {
                            "allowPrivilegeEscalation": False,
                            "capabilities": {"drop": ["ALL"]},
                        },
                    }
                ],
            },
        }
        self._create_attempted = True
        creating = asyncio.create_task(
            self.runtime.checked("create", "-f", "-", data=json.dumps(pod).encode())
        )
        try:
            await asyncio.shield(creating)
        except asyncio.CancelledError:
            await creating
            raise
        await self.runtime.checked(
            "wait",
            "--for=condition=Ready",
            "--timeout=120s",
            f"pod/{self.pod_name}",
            timeout=125,
        )
        self._is_active = True
        return True

    async def stop(self) -> bool:
        if self._create_attempted:
            await self.runtime.checked(
                "delete", "pod", self.pod_name, "--ignore-not-found", "--wait=false"
            )
            self._create_attempted = False
        self._is_active = False
        return True

    async def get_status(self) -> dict:
        status = await self.runtime.checked("get", "pod", self.pod_name, "-o", "json")
        return {
            "session_id": self.session_id,
            "pod": self.pod_name,
            "phase": json.loads(status)["status"]["phase"],
        }

    async def _exec(self, argv, timeout, env=None, data=None):
        command = ["exec", self.pod_name, "-c", "sandbox"]
        if data is not None:
            command.append("-i")
        command.extend(
            [
                "--",
                "timeout",
                "-k",
                "2",
                str(timeout),
                "env",
                *(f"{key}={value}" for key, value in (env or {}).items()),
                *argv,
            ]
        )
        return await self.runtime.kubectl(*command, timeout=timeout + 5, data=data)

    async def run_command(self, argv, timeout, env=None) -> ExecutionResult:
        started = time.monotonic()
        try:
            code, stdout, stderr = await self._exec(argv, timeout, env)
        except asyncio.TimeoutError:
            return ExecutionResult(
                ExecutionStatus.TIMEOUT,
                error="Kubernetes command timed out",
                exit_code=124,
            )
        status = ExecutionStatus.SUCCESS if code == 0 else ExecutionStatus.ERROR
        if code == 124:
            status = ExecutionStatus.TIMEOUT
        return ExecutionResult(
            status,
            stdout.decode("utf-8", errors="replace"),
            stderr.decode("utf-8", errors="replace"),
            execution_time=time.monotonic() - started,
            exit_code=code,
        )

    async def read_file(self, path: str, max_bytes: int) -> bytes:
        code, data, error = await self._exec(
            ["python3", "-c", _READ, path, WORKING_DIR, str(max_bytes)], 30
        )
        if code:
            raise RuntimeError(error.decode("utf-8", errors="replace"))
        return data

    async def write_file(self, path: str, content: bytes) -> None:
        code, _, error = await self._exec(
            ["python3", "-c", _WRITE, path, WORKING_DIR], 30, data=content
        )
        if code:
            raise RuntimeError(error.decode("utf-8", errors="replace"))


class KubernetesRuntime(RemoteSandboxRuntime):
    def __init__(self):
        super().__init__("k8s", KubernetesSandboxSession)
        kubectl = shutil.which("kubectl")
        if kubectl is None:
            raise RuntimeError("Kubernetes sandbox requires kubectl on PATH")
        self.image = os.environ.get("SANDBOX_K8S_IMAGE")
        self.command = [
            kubectl,
            "--namespace",
            os.environ.get("SANDBOX_K8S_NAMESPACE", "default"),
        ]
        if context := os.environ.get("SANDBOX_K8S_CONTEXT"):
            self.command.extend(["--context", context])

    async def kubectl(self, *args, timeout=15, data=None):
        process = await asyncio.create_subprocess_exec(
            *self.command,
            *args,
            stdin=(
                asyncio.subprocess.PIPE
                if data is not None
                else asyncio.subprocess.DEVNULL
            ),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(data), timeout)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            await process.communicate()
            raise
        return process.returncode, stdout, stderr

    async def checked(self, *args, timeout=15, data=None):
        code, stdout, stderr = await self.kubectl(*args, timeout=timeout, data=data)
        if code:
            raise RuntimeError(stderr.decode("utf-8", errors="replace").strip())
        return stdout

    async def health_check(self) -> dict:
        await self.checked("get", "pods", "-o", "name", "--request-timeout=10s")
        return {"runtime": self.runtime_id, "healthy": True}
