"""Regression tests for non-zero exit codes and timeout stdout preservation."""

import json

import pytest

from dbgpt.core.interface.report_capture import (
    ArtifactCaptureContext,
    InMemoryArtifactSink,
)
from dbgpt_app.openapi.api_v1.tools import code_interpreter as ci
from dbgpt_sandbox.sandbox.execution_layer import runtime_factory
from dbgpt_sandbox.sandbox.execution_layer.local_runtime import LocalRuntime


@pytest.fixture(autouse=True)
def local_sandbox_env(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime_factory, "SANDBOX_RUNTIME", "local")
    monkeypatch.setattr(
        LocalRuntime, "_detect_supported_languages", lambda _: ["python", "bash"]
    )
    monkeypatch.setattr(
        "dbgpt.configs.model_config.PILOT_PATH", str(tmp_path / "pilot")
    )
    monkeypatch.setattr(
        "dbgpt.configs.model_config.STATIC_MESSAGE_IMG_PATH",
        str(tmp_path / "images"),
    )


def _text_chunks(raw: str) -> str:
    payload = json.loads(raw)
    return "\n".join(
        chunk["content"]
        for chunk in payload["chunks"]
        if chunk["output_type"] == "text"
    )


@pytest.mark.asyncio
async def test_nonzero_exit_with_stdout_and_empty_stderr_surfaces_exit_code():
    sink = InMemoryArtifactSink(ArtifactCaptureContext(conv_uid="exit-stdout"))
    tool = ci.make_code_interpreter(
        {"conv_id": "exit-stdout", "_report_artifact_sink": sink}
    )

    text = _text_chunks(
        await tool(code="import sys\nprint('checked 12 invoices')\nsys.exit(3)")
    )

    assert "checked 12 invoices" in text
    assert "[ERROR]" in text
    assert "Python exited with code 3" in text
    artifact = next(a for a in sink.snapshot() if a.type == "python")
    assert artifact.status == "failed"
    assert artifact.exit_code == 3
    assert artifact.error == "Python exited with code 3"


@pytest.mark.asyncio
async def test_os_exit_nonzero_with_flushed_stdout_surfaces_exit_code():
    tool = ci.make_code_interpreter({"conv_id": "os-exit"})

    text = _text_chunks(
        await tool(code="import os\nprint('step 1 done', flush=True)\nos._exit(4)")
    )

    assert "step 1 done" in text
    assert "[ERROR]" in text
    assert "Python exited with code 4" in text


@pytest.mark.asyncio
async def test_nonzero_exit_without_output_surfaces_exit_code_not_no_output():
    tool = ci.make_code_interpreter({"conv_id": "silent-exit"})

    text = _text_chunks(await tool(code="import sys\nsys.exit(2)"))

    assert text == "Python exited with code 2"
    assert "(no output" not in text


@pytest.mark.asyncio
async def test_nonzero_exit_with_stderr_preserves_stdout_and_stderr():
    tool = ci.make_code_interpreter({"conv_id": "stderr-exit"})

    text = _text_chunks(
        await tool(
            code=(
                "import sys\n"
                "print('checked 12 invoices')\n"
                "sys.exit('invoice 7 has no date')"
            )
        )
    )

    assert "checked 12 invoices" in text
    assert "[ERROR]" in text
    assert "invoice 7 has no date" in text


@pytest.mark.asyncio
async def test_timeout_preserves_flushed_stdout_real_local_runtime(monkeypatch):
    monkeypatch.setattr(ci, "EXECUTION_TIMEOUT_SECONDS", 0.5)
    sink = InMemoryArtifactSink(ArtifactCaptureContext(conv_uid="timeout-stdout"))
    tool = ci.make_code_interpreter(
        {"conv_id": "timeout-stdout", "_report_artifact_sink": sink}
    )

    text = _text_chunks(
        await tool(code="import time\nprint('step 1 done', flush=True)\ntime.sleep(30)")
    )

    assert "step 1 done" in text
    assert "[ERROR]" in text
    assert "Execution timed out (0.5s limit)" in text
    artifact = next(a for a in sink.snapshot() if a.type == "python")
    assert artifact.status == "timed_out"
    assert "step 1 done" in artifact.stdout
    assert artifact.error == "Execution timed out (0.5s limit)"


@pytest.mark.asyncio
async def test_timeout_without_output_returns_only_timeout_message(monkeypatch):
    async def fake_run(script_path, *, cwd, env, timeout=60):
        return None, b"", b""

    monkeypatch.setattr(ci, "_run_python_file", fake_run)
    tool = ci.make_code_interpreter({"conv_id": "timeout-empty"})

    text = _text_chunks(await tool(code="while True: pass"))

    assert text == "Execution timed out (60s limit)"


@pytest.mark.asyncio
async def test_zero_exit_with_stdout_unchanged():
    tool = ci.make_code_interpreter({"conv_id": "ok-exit"})

    text = _text_chunks(await tool(code="print('checked 12 invoices')"))

    assert text == "checked 12 invoices"


@pytest.mark.asyncio
async def test_truncated_stdout_still_preserves_exit_code_and_timeout(monkeypatch):
    async def fake_exit(script_path, *, cwd, env, timeout=60):
        return 3, ("a" * 200).encode("utf-8"), b""

    monkeypatch.setattr(ci, "_run_python_file", fake_exit)
    tool = ci.make_code_interpreter({"conv_id": "trunc-exit"}, max_output_chars=40)
    exit_text = _text_chunks(await tool(code="print('a' * 200); sys.exit(3)"))
    assert "Output truncated" in exit_text
    assert "Python exited with code 3" in exit_text

    async def fake_timeout(script_path, *, cwd, env, timeout=60):
        return None, ("b" * 200).encode("utf-8"), b""

    monkeypatch.setattr(ci, "_run_python_file", fake_timeout)
    tool_t = ci.make_code_interpreter({"conv_id": "trunc-timeout"}, max_output_chars=40)
    timeout_text = _text_chunks(await tool_t(code="print('b' * 200); time.sleep(99)"))
    assert "Output truncated" in timeout_text
    assert "Execution timed out (60s limit)" in timeout_text
