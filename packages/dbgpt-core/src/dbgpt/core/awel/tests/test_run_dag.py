import asyncio
import gc
import weakref
from typing import List

import pytest

from .. import (
    DAG,
    BranchOperator,
    DAGContext,
    InputOperator,
    JoinOperator,
    MapOperator,
    ReduceStreamOperator,
    SimpleInputSource,
    TaskState,
    WorkflowRunner,
)
from .conftest import (
    _is_async_iterator,
)


@pytest.mark.asyncio
async def test_input_node(runner: WorkflowRunner):
    input_node = InputOperator(SimpleInputSource("hello"), task_id="112232")
    res: DAGContext[str] = await runner.execute_workflow(input_node)
    assert res.current_task_context.current_state == TaskState.SUCCESS
    assert res.current_task_context.task_output.output == "hello"

    async def new_steam_iter(n: int):
        for i in range(n):
            yield i

    num_iter = 10
    steam_input_node = InputOperator(
        SimpleInputSource(new_steam_iter(num_iter)), task_id="112232"
    )
    res: DAGContext[str] = await runner.execute_workflow(steam_input_node)
    assert res.current_task_context.current_state == TaskState.SUCCESS
    output_steam = res.current_task_context.task_output.output_stream
    assert output_steam
    assert _is_async_iterator(output_steam)
    i = 0
    async for x in output_steam:
        assert x == i
        i += 1


@pytest.mark.asyncio
async def test_map_node(runner: WorkflowRunner, stream_input_node: InputOperator):
    with DAG("test_map") as _dag:
        map_node = MapOperator(lambda x: x * 2)
        stream_input_node >> map_node
        res: DAGContext[int] = await runner.execute_workflow(map_node)
        output_steam = res.current_task_context.task_output.output_stream
        assert output_steam
        i = 0
        async for x in output_steam:
            assert x == i * 2
            i += 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "stream_input_node, expect_sum",
    [
        ({"output_streams": [[0, 1, 2, 3]]}, 6),
        ({"output_streams": [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]]}, 55),
    ],
    indirect=["stream_input_node"],
)
async def test_reduce_node(
    runner: WorkflowRunner, stream_input_node: InputOperator, expect_sum: int
):
    with DAG("test_reduce_node") as _dag:
        reduce_node = ReduceStreamOperator(lambda x, y: x + y)
        stream_input_node >> reduce_node
        res: DAGContext[int] = await runner.execute_workflow(reduce_node)
        assert res.current_task_context.current_state == TaskState.SUCCESS
        assert not res.current_task_context.task_output.is_stream
        assert res.current_task_context.task_output.output == expect_sum


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "input_nodes",
    [
        ({"outputs": [0, 1, 2]}),
    ],
    indirect=["input_nodes"],
)
async def test_join_node(runner: WorkflowRunner, input_nodes: List[InputOperator]):
    def join_func(p1, p2, p3) -> int:
        return p1 + p2 + p3

    with DAG("test_join_node") as _dag:
        join_node = JoinOperator(join_func)
        for input_node in input_nodes:
            input_node >> join_node
        res: DAGContext[int] = await runner.execute_workflow(join_node)
        assert res.current_task_context.current_state == TaskState.SUCCESS
        assert not res.current_task_context.task_output.is_stream
        assert res.current_task_context.task_output.output == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "input_node, is_odd",
    [
        ({"outputs": [0]}, False),
        ({"outputs": [1]}, True),
    ],
    indirect=["input_node"],
)
async def test_branch_node(
    runner: WorkflowRunner, input_node: InputOperator, is_odd: bool
):
    def join_func(o1, o2) -> int:
        print(f"join func result, o1: {o1}, o2: {o2}")
        return o1 or o2

    with DAG("test_join_node") as _dag:
        odd_node = MapOperator(
            lambda x: 999, task_id="odd_node", task_name="odd_node_name"
        )
        even_node = MapOperator(
            lambda x: 888, task_id="even_node", task_name="even_node_name"
        )
        join_node = JoinOperator(join_func, can_skip_in_branch=False)
        branch_node = BranchOperator(
            {lambda x: x % 2 == 1: odd_node, lambda x: x % 2 == 0: even_node}
        )
        branch_node >> odd_node >> join_node
        branch_node >> even_node >> join_node

        input_node >> branch_node

        res: DAGContext[int] = await runner.execute_workflow(join_node)
        assert res.current_task_context.current_state == TaskState.SUCCESS
        expect_res = 999 if is_odd else 888
        assert res.current_task_context.task_output.output == expect_res


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "input_node, is_odd",
    [
        ({"outputs": [26]}, False),
        ({"outputs": [3]}, True),
    ],
    indirect=["input_node"],
)
async def test_branch_node_shared_join_default_can_skip(
    runner: WorkflowRunner, input_node: InputOperator, is_odd: bool
):
    """Regression test for issue #2935.

    A JoinOperator shared by both branches of a BranchOperator must still execute
    when only one branch is skipped, even when can_skip_in_branch is left at its
    default value (True).  Previously the skipped branch's downstream traversal
    would incorrectly mark the shared JoinOperator as skipped.
    """

    def join_func(o1, o2) -> int:
        return o1 or o2

    with DAG("test_branch_shared_join") as _dag:
        odd_node = MapOperator(
            lambda x: 999, task_id="odd_node2", task_name="odd_node_name2"
        )
        even_node = MapOperator(
            lambda x: 888, task_id="even_node2", task_name="even_node_name2"
        )
        # Intentionally omit can_skip_in_branch=False to reproduce the bug scenario.
        join_node = JoinOperator(join_func)
        branch_node = BranchOperator(
            {lambda x: x % 2 == 1: odd_node, lambda x: x % 2 == 0: even_node}
        )
        branch_node >> odd_node >> join_node
        branch_node >> even_node >> join_node

        input_node >> branch_node

        res: DAGContext[int] = await runner.execute_workflow(join_node)
        assert res.current_task_context.current_state == TaskState.SUCCESS
        expect_res = 999 if is_odd else 888
        assert res.current_task_context.task_output.output == expect_res


@pytest.mark.asyncio
async def test_failed_call_releases_intermediates() -> None:
    """A failed non-streaming call must release its DAG context (issue #3462).

    The DAG stays loaded for later requests, so intermediates of a failed
    request must be collectible once the call ends, as after a success.
    """

    class Intermediate:
        pass

    refs: list[weakref.ReferenceType[Intermediate]] = []

    def allocate(_) -> Intermediate:
        value = Intermediate()
        refs.append(weakref.ref(value))
        return value

    def fail(_) -> None:
        raise ValueError("map failed")

    with DAG("failed-request") as _dag:
        first = MapOperator(allocate)
        last = MapOperator(fail)
        first >> last

    errors: list[str] = []

    async def request() -> None:
        try:
            await last.call("input")
        except ValueError as e:
            errors.append(str(e))

    # Via a task, as in the issue repro: the request task's frames must be
    # able to unwind (and be collected) for the intermediate to be freed.
    await asyncio.create_task(request())
    assert len(errors) == 1
    assert "map failed" in errors[0]

    await asyncio.sleep(0)
    gc.collect()
    assert refs[0]() is None


@pytest.mark.asyncio
async def test_cleanup_failure_preserves_execution_error() -> None:
    """A failing after-dag-end hook must not replace the execution error.

    The hook runs during failure cleanup; its error is logged separately,
    the original map error reaches the caller, and the DAG context is
    still deregistered so intermediates are released.
    """

    def allocate(_) -> str:
        return "intermediate"

    def fail(_) -> None:
        raise ValueError("map failed")

    async def failing_hook(_task_id: int) -> None:
        raise RuntimeError("cleanup hook failed")

    with DAG("failed-request-cleanup") as dag:
        first = MapOperator(allocate)
        last = MapOperator(fail)
        first >> last
    first.after_dag_end = failing_hook  # type: ignore[method-assign]
    last.after_dag_end = failing_hook  # type: ignore[method-assign]

    errors: list[str] = []

    async def request() -> None:
        try:
            await last.call("input")
        except ValueError as e:
            errors.append(str(e))

    await asyncio.create_task(request())
    assert errors == ["map failed"]
    # The hook failure is logged separately and must not strand the context:
    # the DAG deregisters it even though cleanup raised.
    assert dag._event_loop_task_id_to_ctx == {}


@pytest.mark.asyncio
async def test_successful_call_propagates_cleanup_failure() -> None:
    async def failing_hook(_task_id: int) -> None:
        raise RuntimeError("cleanup hook failed")

    with DAG("successful-request-cleanup") as dag:
        node = MapOperator(lambda value: value)
    node.after_dag_end = failing_hook  # type: ignore[method-assign]

    # An unrelated caller exception is not a failure of the DAG execution.
    try:
        raise LookupError("handled by the caller")
    except LookupError:
        with pytest.raises(RuntimeError, match="cleanup hook failed"):
            await node.call("input")

    assert dag._event_loop_task_id_to_ctx == {}


@pytest.mark.asyncio
async def test_cancelled_call_releases_dag_context() -> None:
    running = asyncio.Event()

    async def wait_for_cancellation(value: str) -> str:
        running.set()
        await asyncio.Event().wait()
        return value

    async def failing_hook(_task_id: int) -> None:
        raise RuntimeError("cleanup hook failed")

    with DAG("cancelled-request") as dag:
        node = MapOperator(wait_for_cancellation)
    node.after_dag_end = failing_hook  # type: ignore[method-assign]

    request = asyncio.create_task(node.call("input"))
    try:
        await asyncio.wait_for(running.wait(), timeout=5)
    finally:
        request.cancel()
    assert dag._event_loop_task_id_to_ctx
    with pytest.raises(asyncio.CancelledError):
        await request

    assert dag._event_loop_task_id_to_ctx == {}


@pytest.mark.asyncio
async def test_failing_end_hook_waits_for_sibling_before_releasing_context() -> None:
    sibling_started = asyncio.Event()
    failure_started = asyncio.Event()
    release_sibling = asyncio.Event()
    sibling_finished = asyncio.Event()
    context_seen: list[bool] = []

    async def failing_hook(_task_id: int) -> None:
        await sibling_started.wait()
        failure_started.set()
        raise RuntimeError("cleanup hook failed")

    async def sibling_hook(task_id: int) -> None:
        sibling_started.set()
        try:
            await release_sibling.wait()
            context_seen.append(task_id in dag._event_loop_task_id_to_ctx)
        finally:
            sibling_finished.set()

    with DAG("failing-end-hook") as dag:
        first = MapOperator(lambda value: value)
        last = MapOperator(lambda value: value)
        first >> last
    first.after_dag_end = failing_hook  # type: ignore[method-assign]
    last.after_dag_end = sibling_hook  # type: ignore[method-assign]

    request = asyncio.create_task(last.call("input"))
    try:
        await asyncio.wait_for(failure_started.wait(), timeout=5)
        # The failed hook has returned, but its sibling still needs the context.
        done, _ = await asyncio.wait({request}, timeout=0.01)
        assert not done
        assert dag._event_loop_task_id_to_ctx
    finally:
        release_sibling.set()
        await asyncio.wait_for(sibling_finished.wait(), timeout=5)
        with pytest.raises(RuntimeError, match="cleanup hook failed"):
            await request

    assert context_seen == [True]
    assert dag._event_loop_task_id_to_ctx == {}


@pytest.mark.asyncio
async def test_end_hook_accepts_future() -> None:
    with DAG("future-end-hook") as dag:
        node = MapOperator(lambda value: value)

    def future_hook(_task_id: int) -> asyncio.Future[None]:
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        future.set_result(None)
        return future

    node.after_dag_end = future_hook  # type: ignore[method-assign]
    assert await node.call("input") == "input"
    assert dag._event_loop_task_id_to_ctx == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("fail_workflow", [False, True])
async def test_cancelled_end_hook_preserves_workflow_failure(
    fail_workflow: bool,
) -> None:
    def execute(value: str) -> str:
        if fail_workflow:
            raise ValueError("map failed")
        return value

    async def cancelled_hook(_task_id: int) -> None:
        raise asyncio.CancelledError("hook cancelled")

    with DAG("cancelled-end-hook") as dag:
        node = MapOperator(execute)
    node.after_dag_end = cancelled_hook  # type: ignore[method-assign]

    if fail_workflow:
        with pytest.raises(ValueError, match="map failed"):
            await node.call("input")
    else:
        with pytest.raises(asyncio.CancelledError):
            await node.call("input")
    assert dag._event_loop_task_id_to_ctx == {}
