"""Offline regression tests for remote workspace and provider boundaries."""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
from pathlib import PurePosixPath
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from dbgpt_sandbox.sandbox.execution_layer import (
    kubernetes_runtime,
    remote_runtime,
)
from dbgpt_sandbox.sandbox.execution_layer.base import (
    ExecutionResult,
    ExecutionStatus,
    SessionConfig,
)
from dbgpt_sandbox.sandbox.execution_layer.cubesandbox_runtime import CubeSandboxRuntime
from dbgpt_sandbox.sandbox.execution_layer.kubernetes_runtime import KubernetesRuntime
from dbgpt_sandbox.sandbox.execution_layer.remote_runtime import (
    READ_FILE,
    RemoteSandboxSession,
    _atomic_write,
    command_args,
)


class MemorySession(RemoteSandboxSession):
    def __init__(self, config):
        super().__init__("session", config, None)
        self.files = {}
        self.commands = []
        self.reads = []
        self.manifest = {}

    async def start(self):
        self._is_active = True
        return True

    async def stop(self):
        self._is_active = False
        return True

    async def get_status(self):
        return {"active": self.is_active}

    async def run_command(self, argv, timeout, env=None):
        self.commands.append((argv, env))
        return ExecutionResult(ExecutionStatus.SUCCESS, json.dumps(self.manifest))

    async def read_file(self, path, max_bytes):
        self.reads.append((path, max_bytes))
        content = self.files[path]
        if len(content) > max_bytes:
            raise ValueError("Sandbox file exceeds size limit")
        return content

    async def write_file(self, path, content):
        self.files[path] = content


@pytest.mark.parametrize("name", ["../outside", "/absolute", "report:time", "a\\b"])
def test_atomic_write_rejects_invalid_artifact_paths(tmp_path, name):
    with pytest.raises(ValueError):
        _atomic_write(tmp_path.resolve(), PurePosixPath(name), b"data")
    assert list(tmp_path.iterdir()) == []


def test_atomic_write_rejects_symlink_destination(tmp_path):
    original = tmp_path / "original"
    original.write_bytes(b"original")
    (tmp_path / "link").symlink_to(original)
    with pytest.raises(ValueError, match="symlink"):
        _atomic_write(tmp_path.resolve(), PurePosixPath("link"), b"changed")
    assert original.read_bytes() == b"original"


@pytest.mark.asyncio
async def test_workspace_mapping_and_python_import_path(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    module = workspace / "helper.py"
    module.write_text("VALUE = 42")
    source = tmp_path / "source.csv"
    source.write_text("41")
    manifest = tmp_path / "files.json"
    manifest.write_text(json.dumps({"sales": str(source), "helper": str(module)}))
    session = MemorySession(
        SessionConfig(
            host_working_dir=str(workspace),
            input_files=[str(source), str(manifest)],
            environment_vars={
                "FILES_JSON": str(manifest),
                "FILE_PATH": str(source),
                "REPORT_RESULT_PATH": str(workspace / "result.json"),
                "PYTHONPATH": "/extra",
            },
        )
    )
    await session.start()
    await session.prepare_workspace()
    await session.execute("import helper")

    _, env = session.commands[-1]
    assert json.loads(session.files[env["FILES_JSON"]]) == {
        "sales": env["FILE_PATH"],
        "helper": "/workspace/helper.py",
    }
    assert session.files[env["FILE_PATH"]] == b"41"
    assert env["REPORT_RESULT_PATH"] == "/workspace/result.json"
    assert env["PYTHONPATH"] == "/workspace:/extra"


@pytest.mark.asyncio
async def test_shell_skill_paths_use_the_uploaded_directory(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "demo.py").write_text("print(42)")
    session = MemorySession(
        SessionConfig(
            language="bash",
            host_working_dir=str(workspace),
            input_files=[str(skills)],
            environment_vars={"SKILLS_DIR": str(skills)},
        )
    )
    await session.start()
    await session.prepare_workspace()
    link_command, _ = session.commands[-1]
    await session.execute(
        f"cd \"{skills}\"; cd '{skills}'; cd {skills}; cd {skills}/\n"
        f'python3 "{skills}/demo.py"; python3 skills/demo.py\n'
        f'printf "%s\\n" "{skills}-other" "{skills}"-other {skills}-other'
    )
    command, env = session.commands[-1]
    remote_skills = env["SKILLS_DIR"]
    assert link_command[-2:] == [remote_skills, "/workspace/skills"]
    assert session.files[f"{remote_skills}/demo.py"] == b"print(42)"
    assert session.files[command[-1]].decode() == (
        f"cd \"{remote_skills}\"; cd '{remote_skills}'; cd {remote_skills}; "
        f"cd {remote_skills}/\n"
        f'python3 "{remote_skills}/demo.py"; python3 skills/demo.py\n'
        f'printf "%s\\n" "{skills}-other" "{skills}"-other {skills}-other'
    )


@pytest.mark.asyncio
async def test_collect_artifacts_continues_within_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(remote_runtime, "_MAX_ARTIFACT_BYTES", 4)
    monkeypatch.setattr(remote_runtime, "_MAX_TOTAL_ARTIFACT_BYTES", 5)
    (tmp_path / "unchanged").write_bytes(b"original")
    session = MemorySession(SessionConfig(host_working_dir=str(tmp_path)))
    await session.prepare_workspace()
    session.manifest = {
        "unchanged": hashlib.sha256(b"original").hexdigest(),
        "first": "changed",
        "invalid:name": "changed",
        "too-big": "changed",
        "last": "changed",
    }
    session.files.update(
        {
            "/workspace/first": b"abc",
            "/workspace/too-big": b"def",
            "/workspace/last": b"de",
        }
    )

    with pytest.raises(RuntimeError) as error:
        await session.collect_artifacts()
    assert "invalid:name" in str(error.value)
    assert "too-big" in str(error.value)
    assert (tmp_path / "first").read_bytes() == b"abc"
    assert (tmp_path / "last").read_bytes() == b"de"
    assert session.reads == [
        ("/workspace/first", 4),
        ("/workspace/too-big", 2),
        ("/workspace/last", 2),
    ]


@pytest.mark.asyncio
async def test_collect_artifacts_rejects_large_manifests_before_reading(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(remote_runtime, "_MAX_ARTIFACT_COUNT", 1)
    session = MemorySession(SessionConfig(host_working_dir=str(tmp_path)))
    session.manifest = {"first": "changed", "second": "changed"}
    with pytest.raises(RuntimeError, match="Too many sandbox artifacts"):
        await session.collect_artifacts()
    monkeypatch.setattr(remote_runtime, "COMMAND_OUTPUT_LIMIT", 16)
    with pytest.raises(RuntimeError, match="manifest exceeds size limit"):
        await session.collect_artifacts()
    assert session.reads == []


@pytest.mark.parametrize(
    ("script", "timeout", "limit", "expected"),
    [
        (
            "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
            "time.sleep(5)",
            1,
            1024,
            124,
        ),
        ("raise SystemExit(137)", 3, 1024, 137),
        ("print('out'); print('err', file=__import__('sys').stderr)", 3, 7, 125),
    ],
)
def test_remote_command_sets_deadline_and_bounds_output(
    monkeypatch, script, timeout, limit, expected
):
    monkeypatch.setattr(remote_runtime, "COMMAND_OUTPUT_LIMIT", limit)
    argv = command_args([sys.executable, "-c", script], timeout)
    result = subprocess.run(
        [sys.executable, *argv[1:]], capture_output=True, timeout=6, check=False
    )
    assert result.returncode == expected
    assert len(result.stdout) + len(result.stderr) <= limit


def test_supervisor_isolated_from_workspace_but_user_imports_still_work(tmp_path):
    (tmp_path / "selectors.py").write_text("VALUE = 42", encoding="utf-8")
    staging = tmp_path / "staging"
    staging.mkdir()
    user_script = staging / "code.py"
    user_script.write_text(
        "from selectors import VALUE\nprint(VALUE)", encoding="utf-8"
    )
    argv = command_args([sys.executable, str(user_script)], 5)
    result = subprocess.run(
        [sys.executable, *argv[1:]],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path)},
        capture_output=True,
        timeout=6,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == b"42\n"


def test_remote_file_reader_uses_a_bounded_regular_file(tmp_path):
    source = tmp_path / "binary"
    source.write_bytes(b"\x00\xff")
    (tmp_path / "link").symlink_to(source)
    for path, limit, encoding, expected in (
        (source, 2, "raw", b"\x00\xff"),
        (source, 2, "base64", b"AP8="),
        (source, 1, "raw", None),
        (tmp_path / "link", 2, "raw", None),
    ):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                READ_FILE,
                str(path),
                str(tmp_path),
                str(limit),
                encoding,
            ],
            capture_output=True,
            check=False,
        )
        if expected is None:
            assert result.returncode != 0
            assert result.stdout == b""
        else:
            assert result.returncode == 0
            assert result.stdout == expected


@pytest.fixture
def k8s(monkeypatch):
    monkeypatch.setattr(kubernetes_runtime.shutil, "which", lambda _: "/bin/kubectl")
    monkeypatch.setenv("SANDBOX_K8S_WORKSPACE_LIMIT_MIB", "600")
    monkeypatch.setenv("SANDBOX_K8S_EPHEMERAL_STORAGE_LIMIT_MIB", "900")
    return KubernetesRuntime()


def network_policy(name, selector, egress=(), policy_types=("Egress",)):
    return {
        "metadata": {"name": name},
        "spec": {
            "podSelector": selector,
            "policyTypes": policy_types,
            "egress": egress,
        },
    }


def policy_response(*additional, deny_egress=()):
    deny = network_policy(
        kubernetes_runtime._EGRESS_POLICY,
        {"matchLabels": kubernetes_runtime._SANDBOX_LABELS},
        deny_egress,
    )
    return json.dumps({"items": [deny, *additional]}).encode()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [RuntimeError("forbidden"), b'{"items": []}', policy_response(deny_egress=[{}])],
)
async def test_k8s_refuses_to_create_pod_without_deny_policy(k8s, response):
    k8s.checked = AsyncMock(side_effect=[response])
    with pytest.raises(RuntimeError, match="NetworkPolicy"):
        await k8s.create_session("session", SessionConfig())
    k8s.checked.assert_awaited_once_with("get", "networkpolicies", "-o", "json")
    assert await k8s.list_sessions() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "selector",
    [
        {},
        {"matchLabels": kubernetes_runtime._SANDBOX_LABELS},
        {
            "matchExpressions": [
                {
                    "key": "app.kubernetes.io/managed-by",
                    "operator": "In",
                    "values": ["dbgpt-sandbox"],
                }
            ]
        },
        {"matchExpressions": [{"key": "tier", "operator": "NotIn", "values": ["job"]}]},
        {
            "matchExpressions": [
                {"key": "app.kubernetes.io/managed-by", "operator": "Exists"}
            ]
        },
        {"matchExpressions": [{"key": "tier", "operator": "DoesNotExist"}]},
    ],
)
async def test_k8s_refuses_pod_if_another_policy_allows_egress(k8s, selector):
    allowing = network_policy("allow-other-egress", selector, egress=[{}])
    k8s.checked = AsyncMock(return_value=policy_response(allowing))
    with pytest.raises(
        RuntimeError, match="allow-other-egress allows sandbox pod egress"
    ):
        await k8s.create_session("session", SessionConfig())
    k8s.checked.assert_awaited_once_with("get", "networkpolicies", "-o", "json")
    assert await k8s.list_sessions() == []


@pytest.mark.asyncio
async def test_k8s_accepts_policies_that_do_not_allow_sandbox_egress(k8s):
    other_pods = network_policy(
        "other-pods",
        {
            "matchLabels": kubernetes_runtime._SANDBOX_LABELS,
            "matchExpressions": [{"key": "tier", "operator": "Exists"}],
        },
        egress=[{}],
    )
    ingress_only = network_policy("ingress-only", {}, policy_types=["Ingress"])
    k8s.checked = AsyncMock(return_value=policy_response(other_pods, ingress_only))
    await k8s.check_egress_policy()
    k8s.checked.assert_awaited_once_with("get", "networkpolicies", "-o", "json")


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", ["wait", "prepare"])
async def test_k8s_deletes_pod_after_failed_setup(k8s, phase):
    failure = RuntimeError("failed setup")
    k8s.checked = AsyncMock(
        side_effect=[policy_response(), b"", failure if phase == "wait" else b"", b""]
    )
    k8s.kubectl = AsyncMock(side_effect=failure)
    with pytest.raises(RuntimeError, match="failed setup"):
        await k8s.create_session("session", SessionConfig())
    assert [call.args[0] for call in k8s.checked.await_args_list] == [
        "get",
        "create",
        "wait",
        "delete",
    ]
    create, delete = k8s.checked.await_args_list[1::2]
    pod = json.loads(create.kwargs["data"])
    assert pod["spec"]["volumes"][0]["emptyDir"] == {"sizeLimit": "600Mi"}
    assert (
        pod["spec"]["containers"][0]["resources"]["limits"]["ephemeral-storage"]
        == "900Mi"
    )
    assert delete.args[1:3] == ("pod", pod["metadata"]["name"])
    assert await k8s.list_sessions() == []


@pytest.mark.asyncio
async def test_k8s_cancelled_execution_deletes_pod(k8s):
    k8s.checked = AsyncMock(side_effect=[policy_response(), b"", b"", b""])
    k8s.kubectl = AsyncMock(return_value=(0, b"", b""))
    session = await k8s.create_session("session", SessionConfig(language="bash"))
    running = asyncio.Event()

    async def run_after_upload(*args, **kwargs):
        if kwargs["data"] is not None:
            return 0, b"", b""
        running.set()
        await asyncio.Future()

    k8s.kubectl.side_effect = run_after_upload
    execution = asyncio.create_task(session.execute("printf hello"))
    await asyncio.wait_for(running.wait(), 5)
    execution.cancel()
    with pytest.raises(asyncio.CancelledError):
        await execution
    assert k8s.checked.await_args.args[:3] == ("delete", "pod", session.pod_name)
    assert not session.is_active


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", ["stdout", "stderr"])
async def test_k8s_bounds_local_kubectl_output(k8s, monkeypatch, stream):
    k8s.command = [sys.executable, "-c"]
    monkeypatch.setattr(kubernetes_runtime, "COMMAND_OUTPUT_LIMIT", 16)
    with pytest.raises(RuntimeError, match="kubectl exceeded the output limit"):
        await k8s.kubectl(
            f"import sys; sys.{stream}.write('x' * 64)", stdout_limit=16, timeout=5
        )


@pytest.mark.asyncio
async def test_k8s_transfer_deadline_scales_with_size(k8s):
    k8s.kubectl = AsyncMock(return_value=(0, b"", b""))
    session = k8s._session_type("session", SessionConfig(), k8s)
    await session.read_file("/workspace/file", 2 * 1024 * 1024)
    await session.write_file("/workspace/file", b"x" * 1024 * 1024)
    assert [call.kwargs["timeout"] for call in k8s.kubectl.await_args_list] == [39, 37]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("opt_in", "network_disabled", "expected"),
    [(None, False, False), ("1", False, True), ("1", True, False)],
)
async def test_cube_network_default_and_expired_cleanup(
    monkeypatch, opt_in, network_disabled, expected
):
    class SandboxGone(Exception):
        pass

    sandbox = Mock(traffic_access_token="private")
    sandbox.commands.run.return_value = SimpleNamespace(
        exit_code=0, stdout="", stderr=""
    )
    sandbox.kill.side_effect = SandboxGone
    sdk = SimpleNamespace(create=Mock(return_value=sandbox))
    monkeypatch.setitem(
        sys.modules,
        "cubesandbox",
        SimpleNamespace(Config=Mock(), Sandbox=sdk, SandboxNotFoundError=SandboxGone),
    )
    monkeypatch.setenv("CUBE_API_URL", "https://example.invalid")
    monkeypatch.setenv("CUBE_API_KEY", "test")
    monkeypatch.setenv("CUBE_TEMPLATE_ID", "test")
    if opt_in is None:
        monkeypatch.delenv("SANDBOX_CUBE_ALLOW_INTERNET", raising=False)
    else:
        monkeypatch.setenv("SANDBOX_CUBE_ALLOW_INTERNET", opt_in)
    runtime = CubeSandboxRuntime()
    session = await runtime.create_session(
        "session", SessionConfig(network_disabled=network_disabled)
    )
    assert runtime.sdk.create.call_args.kwargs["allow_internet_access"] is expected
    assert await runtime.destroy_session("session")
    sandbox.kill.assert_called_once()
    sandbox.close.assert_called_once()
    assert not session.is_active
    assert session.sandbox is None
    assert await runtime.list_sessions() == []
