"""A local timeout must preserve progress without extending the deadline."""

import asyncio

import pytest

from dbgpt_sandbox.sandbox.execution_layer.base import ExecutionStatus, SessionConfig
from dbgpt_sandbox.sandbox.execution_layer.local_runtime import LocalSandboxSession


@pytest.mark.asyncio
@pytest.mark.parametrize("inherited_pipes", [False, True])
async def test_timeout_preserves_flushed_stdout(tmp_path, inherited_pipes):
    session = LocalSandboxSession(
        "partial-output",
        SessionConfig(working_dir=str(tmp_path), timeout=1, validate_code=False),
    )
    code = "import subprocess, sys, time\nprint('progress', flush=True)\n"
    if inherited_pipes:
        # The parent exits within the deadline. Its child keeps both pipes
        # open past that deadline, but for less than another full second.
        code += (
            "time.sleep(0.6)\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(0.7)'])"
        )
    else:
        code += "time.sleep(10)"

    assert await session.start()
    try:
        result = await asyncio.wait_for(session.execute(code), timeout=5)
        assert result.status == ExecutionStatus.TIMEOUT
        assert result.output.splitlines() == ["progress"]
        assert not session.process_pool
    finally:
        await session.stop()
        if inherited_pipes:
            # Let the short-lived child close its pipes before the test loop closes.
            await asyncio.sleep(0.8)
