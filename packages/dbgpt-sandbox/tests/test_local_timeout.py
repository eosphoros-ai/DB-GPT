"""A local timeout must preserve progress without extending the deadline."""

import asyncio
import os
from contextlib import suppress

import psutil
import pytest

from dbgpt_sandbox.sandbox.execution_layer.base import ExecutionStatus, SessionConfig
from dbgpt_sandbox.sandbox.execution_layer.local_runtime import LocalSandboxSession


async def _wait_for_exit(pid):
    with suppress(psutil.NoSuchProcess):
        child = psutil.Process(pid)
        while child.status() != psutil.STATUS_ZOMBIE:
            await asyncio.sleep(0.02)


@pytest.mark.asyncio
async def test_timeout_preserves_flushed_stdout(tmp_path):
    session = LocalSandboxSession(
        "partial-output",
        SessionConfig(working_dir=str(tmp_path), timeout=1, validate_code=False),
    )
    code = "import time\nprint('progress', flush=True)\ntime.sleep(10)"
    assert await session.start()
    try:
        result = await asyncio.wait_for(session.execute(code), timeout=5)
        assert result.status == ExecutionStatus.TIMEOUT
        assert result.output.splitlines() == ["progress"]
    finally:
        await session.stop()


@pytest.mark.skipif(os.name != "posix", reason="requires a POSIX process group")
@pytest.mark.asyncio
async def test_timeout_stops_descendant_holding_inherited_pipes(tmp_path):
    session = LocalSandboxSession(
        "inherited-pipes",
        SessionConfig(working_dir=str(tmp_path), timeout=2, validate_code=False),
    )
    # Each phase fits separately in two seconds. The child would close its
    # pipes after the original deadline and then continue running independently.
    child_code = (
        "import os, time; time.sleep(1.4); os.close(1); os.close(2); time.sleep(30)"
    )
    code = (
        "import subprocess, sys, time\n"
        "from pathlib import Path\n"
        "time.sleep(1.2)\n"
        f"child = subprocess.Popen([sys.executable, '-c', {child_code!r}])\n"
        "Path('child.pid').write_text(str(child.pid))\n"
        "print('spawned', flush=True)\n"
    )
    pid_file = tmp_path / "child.pid"
    assert await session.start()
    try:
        result = await asyncio.wait_for(session.execute(code), timeout=6)
        assert result.status == ExecutionStatus.TIMEOUT
        assert result.output.strip() == "spawned"
        await asyncio.wait_for(_wait_for_exit(int(pid_file.read_text())), timeout=1)
    finally:
        await session.stop()
        if pid_file.exists():
            pid = int(pid_file.read_text())
            with suppress(psutil.NoSuchProcess):
                child = psutil.Process(pid)
                if child.status() != psutil.STATUS_ZOMBIE:
                    child.kill()
            await asyncio.wait_for(_wait_for_exit(pid), timeout=2)
