"""A local timeout must preserve progress without extending the deadline."""

import asyncio
import os
import threading
from concurrent.futures import ThreadPoolExecutor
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


async def _cleanup_child(pid_file):
    if pid_file.exists() and pid_file.read_text():
        pid = int(pid_file.read_text())
        with suppress(psutil.NoSuchProcess):
            child = psutil.Process(pid)
            if child.status() != psutil.STATUS_ZOMBIE:
                child.kill()
        await asyncio.wait_for(_wait_for_exit(pid), timeout=2)


@pytest.mark.asyncio
async def test_timeout_preserves_flushed_stdout_and_stderr(tmp_path):
    session = LocalSandboxSession(
        "partial-output",
        SessionConfig(working_dir=str(tmp_path), timeout=3, validate_code=False),
    )
    code = (
        "import sys, time\n"
        "print('progress', flush=True)\n"
        "print('retrying', file=sys.stderr, flush=True)\n"
        "time.sleep(10)"
    )
    assert await session.start()
    try:
        result = await asyncio.wait_for(session.execute(code), timeout=7)
        assert result.status == ExecutionStatus.TIMEOUT
        assert result.output.splitlines() == ["progress"]
        assert result.error.splitlines() == ["执行超时 (3秒)", "retrying"]
    finally:
        await session.stop()


@pytest.mark.skipif(os.name != "posix", reason="requires a POSIX process group")
@pytest.mark.parametrize("separate_session", [False, True])
def test_timeout_stops_descendant_holding_inherited_pipes(tmp_path, separate_session):
    session = LocalSandboxSession(
        "inherited-pipes",
        SessionConfig(working_dir=str(tmp_path), timeout=4, validate_code=False),
    )
    # Each phase fits separately in four seconds. The child would close its
    # pipes after the original deadline and then continue running independently.
    child_code = (
        "import os, time; time.sleep(3.4); os.close(1); os.close(2); time.sleep(30)"
    )
    code = (
        "import subprocess, sys, time\n"
        "from pathlib import Path\n"
        "time.sleep(1.2)\n"
        f"child = subprocess.Popen([sys.executable, '-c', {child_code!r}], "
        f"start_new_session={separate_session})\n"
        "Path('child.pid').write_text(str(child.pid))\n"
        "print('spawned', flush=True)\n"
    )
    if separate_session:
        # The child is outside the process group. Keep its parent alive so
        # cleanup can discover it through the process tree.
        code += "child.wait()\n"
    pid_file = tmp_path / "child.pid"

    async def run_with_busy_executor():
        assert await session.start()
        # Neither group signalling nor descendant discovery can queue here.
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=1))
        release = threading.Event()
        busy = loop.run_in_executor(None, release.wait)
        try:
            result = await asyncio.wait_for(session.execute(code), timeout=8)
            assert result.status == ExecutionStatus.TIMEOUT
            assert result.output.strip() == "spawned"
            assert not session.process_pool
            await asyncio.wait_for(_wait_for_exit(int(pid_file.read_text())), timeout=1)
        finally:
            release.set()
            await busy
            await session.stop()
            await _cleanup_child(pid_file)

    asyncio.run(run_with_busy_executor())


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX sessions")
@pytest.mark.asyncio
async def test_cancellation_stops_child_in_another_session(tmp_path):
    session = LocalSandboxSession(
        "child-session",
        SessionConfig(working_dir=str(tmp_path), timeout=60, validate_code=False),
    )
    code = (
        "import subprocess, sys\n"
        "from pathlib import Path\n"
        "child = subprocess.Popen("
        "[sys.executable, '-c', 'import time; time.sleep(30)'], "
        "start_new_session=True)\n"
        "Path('child.pid').write_text(str(child.pid))\n"
        "child.wait()\n"
    )
    pid_file = tmp_path / "child.pid"

    async def wait_for_child():
        while not pid_file.exists() or not pid_file.read_text():
            await asyncio.sleep(0.02)

    assert await session.start()
    task = asyncio.create_task(session.execute(code))
    try:
        await asyncio.wait_for(wait_for_child(), timeout=20)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=5)
        await asyncio.wait_for(_wait_for_exit(int(pid_file.read_text())), timeout=2)
    finally:
        task.cancel()
        await _cleanup_child(pid_file)
        with suppress(asyncio.CancelledError):
            await task
        await session.stop()
