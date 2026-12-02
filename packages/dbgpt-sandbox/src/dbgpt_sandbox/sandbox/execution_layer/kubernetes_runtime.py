"""Provision Python/Shell sandboxes as Kubernetes Pods."""

import asyncio
import json
import os
import shutil
import time
import uuid

from ..config import SANDBOX_AGENT_IMAGE, WORKING_DIR
from .base import ExecutionResult
from .remote_runtime import (
    CHECK_FILE,
    COMMAND_OUTPUT_LIMIT,
    READ_FILE,
    RemoteSandboxRuntime,
    RemoteSandboxSession,
    command_args,
    command_result,
    transfer_timeout,
)

_SANDBOX_LABELS = {"app.kubernetes.io/managed-by": "dbgpt-sandbox"}
_EGRESS_POLICY = "dbgpt-sandbox-deny-egress"

_WRITE = (
    CHECK_FILE
    + """
import shutil
path.parent.mkdir(parents=True, exist_ok=True)
with path.open("wb") as target:
    shutil.copyfileobj(sys.stdin.buffer, target)
"""
)


class _OutputLimitExceeded(RuntimeError):
    pass


async def _read_output(stream: asyncio.StreamReader, limit: int) -> bytes:
    data = bytearray()
    while chunk := await stream.read(min(65536, limit - len(data) + 1)):
        if len(data) + len(chunk) > limit:
            raise _OutputLimitExceeded("kubectl exceeded the output limit")
        data.extend(chunk)
    return bytes(data)


async def _discard_output(stream: asyncio.StreamReader) -> None:
    while await stream.read(65536):
        pass


async def _send_input(stream: asyncio.StreamWriter, data: bytes) -> None:
    try:
        for start in range(0, len(data), 65536):
            stream.write(data[start : start + 65536])
            await stream.drain()
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        stream.close()


def _storage_limit(variable: str, default_mib: int) -> str:
    size = int(os.environ.get(variable, str(default_mib)))
    if size <= 0:
        raise ValueError(f"{variable} must be a positive number of MiB")
    return f"{size}Mi"


def _selects_sandbox_pod(selector: dict) -> bool:
    if any(
        _SANDBOX_LABELS.get(key) != value
        for key, value in selector.get("matchLabels", {}).items()
    ):
        return False
    for expression in selector.get("matchExpressions", ()):
        value = _SANDBOX_LABELS.get(expression["key"])
        operator = expression["operator"]
        match operator:
            case "In":
                matches = value in expression["values"]
            case "NotIn":
                matches = value not in expression["values"]
            case "Exists":
                matches = value is not None
            case "DoesNotExist":
                matches = value is None
            case _:
                raise RuntimeError(f"Unsupported NetworkPolicy selector: {operator}")
        if not matches:
            return False
    return True


class KubernetesSandboxSession(RemoteSandboxSession):
    def __init__(self, session_id, config, runtime):
        super().__init__(session_id, config, runtime)
        self.pod_name = "dbgpt-" + uuid.uuid4().hex
        self._create_attempted = False

    async def start(self) -> bool:
        await self.runtime.check_egress_policy()
        pod = {
            "apiVersion": "v1",
            "kind": "Pod",
            "metadata": {
                "name": self.pod_name,
                "labels": _SANDBOX_LABELS,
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
                "volumes": [
                    {
                        "name": "workspace",
                        "emptyDir": {"sizeLimit": self.runtime.workspace_size},
                    }
                ],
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
                                "ephemeral-storage": self.runtime.ephemeral_storage,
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

    async def _exec(
        self, argv, timeout, env=None, data=None, stdout_limit=COMMAND_OUTPUT_LIMIT
    ):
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
                "--",
                *(f"{key}={value}" for key, value in (env or {}).items()),
                *argv,
            ]
        )
        return await self.runtime.kubectl(
            *command, timeout=timeout + 5, data=data, stdout_limit=stdout_limit
        )

    async def run_command(self, argv, timeout, env=None) -> ExecutionResult:
        started = time.monotonic()
        try:
            code, stdout, stderr = await self._exec(
                command_args(argv, timeout), timeout + 3, env
            )
        except asyncio.TimeoutError:
            return command_result(124, "", "Kubernetes command timed out", started)
        except _OutputLimitExceeded as exc:
            return command_result(125, "", str(exc), started)
        return command_result(
            code,
            stdout.decode("utf-8", errors="replace"),
            stderr.decode("utf-8", errors="replace"),
            started,
        )

    async def read_file(self, path: str, max_bytes: int) -> bytes:
        try:
            code, data, error = await self._exec(
                ["python3", "-c", READ_FILE, path, WORKING_DIR, str(max_bytes), "raw"],
                transfer_timeout(max_bytes),
                stdout_limit=max_bytes,
            )
        except asyncio.TimeoutError as exc:
            raise RuntimeError("Kubernetes file read timed out") from exc
        if code == 124:
            raise RuntimeError("Kubernetes file read timed out")
        if code:
            raise RuntimeError(error.decode("utf-8", errors="replace"))
        return data

    async def write_file(self, path: str, content: bytes) -> None:
        try:
            code, _, error = await self._exec(
                ["python3", "-c", _WRITE, path, WORKING_DIR],
                transfer_timeout(len(content)),
                data=content,
            )
        except asyncio.TimeoutError as exc:
            raise RuntimeError("Kubernetes file write timed out") from exc
        if code == 124:
            raise RuntimeError("Kubernetes file write timed out")
        if code:
            raise RuntimeError(error.decode("utf-8", errors="replace"))


class KubernetesRuntime(RemoteSandboxRuntime):
    def __init__(self):
        super().__init__("k8s", KubernetesSandboxSession)
        kubectl = shutil.which("kubectl")
        if kubectl is None:
            raise RuntimeError("Kubernetes sandbox requires kubectl on PATH")
        self.image = os.environ.get("SANDBOX_K8S_IMAGE")
        self.workspace_size = _storage_limit("SANDBOX_K8S_WORKSPACE_LIMIT_MIB", 1024)
        self.ephemeral_storage = _storage_limit(
            "SANDBOX_K8S_EPHEMERAL_STORAGE_LIMIT_MIB", 2048
        )
        self.command = [
            kubectl,
            "--namespace",
            os.environ.get("SANDBOX_K8S_NAMESPACE", "default"),
        ]
        if context := os.environ.get("SANDBOX_K8S_CONTEXT"):
            self.command.extend(["--context", context])

    async def check_egress_policy(self) -> None:
        try:
            policy_list = await self.checked("get", "networkpolicies", "-o", "json")
        except (OSError, RuntimeError, asyncio.TimeoutError) as exc:
            raise RuntimeError(
                f"Could not list Kubernetes sandbox NetworkPolicy resources: {exc}"
            ) from exc
        policies = {
            item["metadata"]["name"]: item["spec"]
            for item in json.loads(policy_list)["items"]
        }
        deny_policy = policies.get(_EGRESS_POLICY)
        if (
            deny_policy is None
            or not _selects_sandbox_pod(deny_policy["podSelector"])
            or "Egress" not in deny_policy.get("policyTypes", ())
            or deny_policy.get("egress")
        ):
            raise RuntimeError(
                f"Required NetworkPolicy {_EGRESS_POLICY} must deny sandbox pod egress"
            )
        for name, spec in policies.items():
            # An omitted policyTypes includes Egress when egress rules are present.
            if (
                spec.get("egress")
                and "Egress" in (spec.get("policyTypes") or ["Egress"])
                and _selects_sandbox_pod(spec["podSelector"])
            ):
                raise RuntimeError(f"NetworkPolicy {name} allows sandbox pod egress")

    async def kubectl(
        self, *args, timeout=15, data=None, stdout_limit=COMMAND_OUTPUT_LIMIT
    ):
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
        stdout_task = asyncio.create_task(_read_output(process.stdout, stdout_limit))
        stderr_task = asyncio.create_task(
            _read_output(process.stderr, COMMAND_OUTPUT_LIMIT)
        )
        tasks = [stdout_task, stderr_task, asyncio.create_task(process.wait())]
        if data is not None:
            tasks.append(asyncio.create_task(_send_input(process.stdin, data)))
        try:
            await asyncio.wait_for(asyncio.gather(*tasks), timeout)
        except (Exception, asyncio.CancelledError):
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.gather(
                _discard_output(process.stdout),
                _discard_output(process.stderr),
                process.wait(),
            )
            raise
        return process.returncode, stdout_task.result(), stderr_task.result()

    async def checked(self, *args, timeout=15, data=None):
        code, stdout, stderr = await self.kubectl(*args, timeout=timeout, data=data)
        if code:
            raise RuntimeError(stderr.decode("utf-8", errors="replace").strip())
        return stdout

    async def health_check(self) -> dict:
        await self.checked("get", "pods", "-o", "name", "--request-timeout=10s")
        return {"runtime": self.runtime_id, "healthy": True}
