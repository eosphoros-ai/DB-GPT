"""Opt-in integration tests for configured Kubernetes and CubeSandbox providers."""

import asyncio
import base64
import json
import os
import uuid

import pytest

from dbgpt_app.openapi.api_v1.tools._execution import run_code
from dbgpt_sandbox.sandbox.execution_layer import runtime_factory
from dbgpt_sandbox.sandbox.execution_layer.base import ExecutionStatus, SessionConfig
from dbgpt_sandbox.sandbox.execution_layer.runtime_factory import RuntimeFactory

RUNTIME = os.environ.get("DBGPT_TEST_REMOTE_RUNTIME")
pytestmark = pytest.mark.skipif(
    RUNTIME not in {"k8s", "cubesandbox"},
    reason="Remote sandbox provider not configured",
)


@pytest.fixture(autouse=True)
def select_runtime(monkeypatch):
    monkeypatch.setattr(runtime_factory, "SANDBOX_RUNTIME", RUNTIME)


@pytest.mark.asyncio
async def test_remote_tool_handoff_and_file_manifest(tmp_path):
    workspace = tmp_path / "workspace"
    source = tmp_path / "sales'; name.csv"
    source.write_text("41", encoding="utf-8")
    manifest = tmp_path / "files.json"
    manifest.write_text(json.dumps({"sales": str(source)}), encoding="utf-8")
    state_file = workspace / ".report-executions" / "result.json"

    workspace.mkdir()
    state_file.parent.mkdir()
    result = await run_code(
        """
import json
import os
from pathlib import Path
source = json.loads(Path(os.environ["FILES_JSON"]).read_text())["sales"]
assert source == os.environ["FILE_PATH"]
value = int(Path(source).read_text()) + 1
Path(os.environ["REPORT_RESULT_PATH"]).write_text(str(value))
Path("result.bin").write_bytes(bytes([0, 255, value]))
print("中文")
""",
        language="python",
        work_dir=str(workspace),
        env={
            "FILE_PATH": str(source),
            "FILES_JSON": str(manifest),
            "PLOT_DIR": str(workspace),
            "REPORT_RESULT_PATH": str(state_file),
        },
    )
    assert result.status == ExecutionStatus.SUCCESS, result
    assert result.output.strip() == "中文"
    assert state_file.read_text(encoding="utf-8") == "42"
    assert (workspace / "result.bin").read_bytes() == bytes([0, 255, 42])

    result = await run_code(
        "cat .report-executions/result.json",
        language="bash",
        work_dir=str(workspace),
    )
    assert result.status == ExecutionStatus.SUCCESS, result
    assert result.output == "42"


@pytest.mark.asyncio
async def test_remote_session_file_boundary_and_timeout():
    runtime = RuntimeFactory.create()
    assert runtime.runtime_id == RUNTIME
    assert (await runtime.health_check())["healthy"]
    session_id = uuid.uuid4().hex
    session = await runtime.create_session(
        session_id, SessionConfig(language="bash", timeout=1)
    )
    try:
        result = await session.execute(
            "printf hello > result.txt; ln -s /etc/passwd symlink.txt"
        )
        assert result.status == ExecutionStatus.SUCCESS, result
        file = await session.get_file_content("/workspace/result.txt")
        assert base64.b64decode(file.output) == b"hello"
        assert (await session.get_file_content("../etc/passwd")).status == "error"
        assert (await session.get_file_content("symlink.txt")).status == "error"
        assert (await session.execute("sleep 10")).status == ExecutionStatus.TIMEOUT
    finally:
        assert await runtime.destroy_session(session_id)
    assert not await runtime.list_sessions()


@pytest.mark.asyncio
async def test_cancellation_stops_the_remote_session():
    runtime = RuntimeFactory.create()
    session_id = uuid.uuid4().hex
    session = await runtime.create_session(
        session_id, SessionConfig(language="bash", timeout=30)
    )
    sandbox = session.sandbox if RUNTIME == "cubesandbox" else None
    try:
        execution = asyncio.create_task(session.execute("touch started; sleep 30"))
        try:
            for _ in range(30):
                if (await session.get_file_content("started")).status == "success":
                    break
                await asyncio.sleep(0.2)
            else:
                pytest.fail("Remote command never started")
            execution.cancel()
            with pytest.raises(asyncio.CancelledError):
                await execution
            assert not session.is_active
            if RUNTIME == "k8s":
                await runtime.checked(
                    "wait",
                    "--for=delete",
                    "--timeout=30s",
                    f"pod/{session.pod_name}",
                    timeout=35,
                )
            else:
                try:
                    with pytest.raises(runtime.not_found_error):
                        await asyncio.to_thread(sandbox.get_info)
                finally:
                    await asyncio.to_thread(sandbox.close)
        finally:
            if not execution.done():
                execution.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await execution
    finally:
        assert await runtime.destroy_session(session_id)
