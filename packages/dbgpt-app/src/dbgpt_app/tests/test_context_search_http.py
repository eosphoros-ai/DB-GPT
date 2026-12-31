"""Exercise the selected Context backend through native tools and real HTTP."""

import asyncio
import json
import socket
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Iterator, NoReturn, Tuple

import httpx
import pytest

from dbgpt.agent.resource.tool.exceptions import ToolExecutionException
from dbgpt.agent.resource.tool.pack import ToolPack
from dbgpt_app.openapi.api_v1.tools import web_tools

KEY = "context-fixture-'\\\"-credential"
QUERY = "public documentation fixture"
ROW = {
    "title": "Official documentation",
    "url": "https://go.dev/doc/",
    "description": "Search description",
    "highlights": {"code": "SUCCESS", "highlights": ["Verified passage"]},
}


@pytest.fixture
def provider_http(monkeypatch: pytest.MonkeyPatch) -> Iterator[Dict[str, Any]]:
    state = {
        "status": 200,
        "body": {"results": [ROW, ROW, ROW]},
        "requests": [],
        "origins": [],
        "fallbacks": [],
        "mode": "normal",
    }
    release = threading.Event()
    state["request_received"] = threading.Event()
    state["release_response"] = release

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            state["requests"].append(
                {
                    "path": self.path,
                    "body": json.loads(raw),
                    "authorization": self.headers.get("Authorization"),
                }
            )
            if state["mode"] == "reset":
                self.connection.shutdown(socket.SHUT_RDWR)
                self.connection.close()
                return
            body = state["body"]
            raw = json.dumps(body).encode() if not isinstance(body, bytes) else body
            self.send_response(state["status"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            if state["status"] in (302, 307):
                self.send_header(
                    "Location", f"http://127.0.0.1:{server.server_port}/sink"
                )
            self.end_headers()
            if state["mode"] == "stall":
                self.wfile.write(raw[:1])
                self.wfile.flush()
                release.wait(45)
            elif state["mode"] == "trickle":
                start = time.monotonic()
                while time.monotonic() - start < 45 and not release.wait(0.1):
                    try:
                        self.wfile.write(b" ")
                        self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        return
                return
            elif state["mode"] == "gate":
                state["request_received"].set()
                release.wait(45)
            try:
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    original_build_request = httpx.Client.build_request

    def local_build_request(
        client: httpx.Client | httpx.AsyncClient,
        method: str,
        url: httpx.URL | str,
        *args: Any,
        **kwargs: Any,
    ) -> httpx.Request:
        state["origins"].append(str(url))
        assert str(url) == "https://api.context.dev/v1/web/search"
        return original_build_request(
            client,
            method,
            f"http://127.0.0.1:{server.server_port}/v1/web/search",
            *args,
            **kwargs,
        )

    def forbidden_fallback(name: str) -> Callable[[str, int], NoReturn]:
        def fail(_query: str, _count: int) -> NoReturn:
            state["fallbacks"].append(name)
            raise AssertionError("Selected Context must not dispatch another backend")

        return fail

    monkeypatch.setattr(httpx.Client, "build_request", local_build_request)
    monkeypatch.setattr(httpx.AsyncClient, "build_request", local_build_request)
    monkeypatch.setenv("DBGPT_WEB_SEARCH_PROVIDER", "context")
    monkeypatch.setenv("CONTEXT_DEV_API_KEY", KEY)
    for name in ("bing", "duckduckgo", "baidu"):
        monkeypatch.setitem(web_tools._PROVIDERS, name, forbidden_fallback(name))
    try:
        yield state
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def invoke(**arguments: Any) -> Dict[str, Any]:
    pack = ToolPack([web_tools.make_web_search()])
    return json.loads(pack.execute(resource_name="web_search", **arguments))


def text(envelope: Dict[str, Any]) -> str:
    return envelope["chunks"][0]["content"]


def assert_private_error_safe(
    envelope: Dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    errors = [
        value
        for record in caplog.records
        if record.name == web_tools.__name__
        for value in record.args
        if isinstance(value, Exception)
    ]
    assert errors, "The native provider failure should be observable in its logger"
    rendered = json.dumps(envelope) + caplog.text
    for error in errors:
        assert error.__cause__ is None and error.__context__ is None
        rendered += repr(error) + repr(error.__dict__)
        rendered += "".join(traceback.format_exception(error))
    assert KEY not in rendered
    assert repr(KEY)[1:-1] not in rendered
    assert "private payload" not in rendered


@pytest.mark.parametrize(
    "count, expected",
    [(1, 1), (None, 8), (100, 10), (0, 8), (False, 8), (True, 1), ("2", 2)],
)
def test_native_tool_requests_exact_count_and_highlights(
    provider_http, count, expected
):
    provider_http["body"] = {"results": [ROW] * 15}
    args = {"query": QUERY}
    if count is not None:
        args["max_results"] = count
    envelope = invoke(**args)
    assert "via context" in text(envelope)
    assert envelope["chunks"][1]["output_type"] == "search_results"
    assert len(envelope["chunks"][1]["items"]) == expected
    assert envelope["chunks"][1]["items"][0]["snippet"] == "Verified passage"
    assert provider_http["requests"] == [
        {
            "path": "/v1/web/search",
            "authorization": "Bearer " + KEY,
            "body": {
                "query": QUERY,
                "numResults": expected,
                "highlightsOptions": {"enabled": True},
            },
        }
    ]
    assert not provider_http["fallbacks"]


@pytest.mark.parametrize("code", ["TIMEOUT", "FUTURE_STATUS"])
def test_failed_highlights_do_not_reuse_stale_passages(provider_http, code):
    row = dict(ROW, highlights={"code": code, "highlights": ["Stale passage"]})
    provider_http["body"] = {"results": [row]}
    envelope = invoke(query=QUERY, max_results=1)
    assert "Search description" in text(envelope)
    assert "Highlights unavailable" in text(envelope)
    assert "Stale passage" not in text(envelope)
    assert not provider_http["fallbacks"]


@pytest.mark.parametrize(
    "highlights",
    [
        None,
        {"code": "SUCCESS", "highlights": None},
        {"code": "SUCCESS", "highlights": []},
    ],
)
def test_missing_or_empty_highlights_has_a_labelled_description(
    provider_http, highlights
):
    provider_http["body"] = {"results": [dict(ROW, highlights=highlights)]}
    envelope = invoke(query=QUERY, max_results=1)
    assert "Highlights unavailable" in text(envelope)
    assert "Search description" in text(envelope)
    assert not provider_http["fallbacks"]


def test_valid_empty_results_do_not_fall_back(provider_http):
    provider_http["body"] = {"results": []}
    envelope = invoke(query=QUERY)
    assert "No results" in text(envelope)
    assert "failed" not in text(envelope)
    assert len(provider_http["requests"]) == 1
    assert not provider_http["fallbacks"]


@pytest.mark.parametrize("status", [401, 402, 403, 429, 500])
def test_http_failures_preserve_status_without_payloads(provider_http, caplog, status):
    provider_http.update(status=status, body=(KEY + " private payload").encode())
    envelope = invoke(query=QUERY)
    assert f"HTTP {status}" in text(envelope)
    assert_private_error_safe(envelope, caplog)
    assert not provider_http["fallbacks"]


@pytest.mark.parametrize(
    "body",
    [
        b"not-json " + KEY.encode(),
        {},
        {"results": None},
        {"results": {}},
        {"results": [], "partial": True},
        {"results": [], "partial": None},
        {"results": [dict(ROW, highlights={})]},
        {"results": [dict(ROW, highlights={"code": 123})]},
        {"results": [dict(ROW, highlights={"code": "SUCCESS", "highlights": [42]})]},
        {"results": [dict(ROW, description={"private payload": KEY}, highlights=None)]},
        {"results": [dict(ROW, url="https://user:password@example.com/")]},
        {"results": [dict(ROW, url="javascript:alert(1)")]},
    ],
)
def test_invalid_or_partial_response_is_a_safe_failure(provider_http, caplog, body):
    provider_http["body"] = body
    envelope = invoke(query=QUERY)
    assert "Context.dev" in text(envelope) and "invalid" in text(envelope).lower()
    assert_private_error_safe(envelope, caplog)
    assert "password" not in json.dumps(envelope) + caplog.text
    assert not provider_http["fallbacks"]


@pytest.mark.parametrize("status", [302, 307])
def test_redirects_do_not_forward_credentials(provider_http, status):
    provider_http.update(status=status, body=b"")
    envelope = invoke(query=QUERY)
    assert f"HTTP {status}" in text(envelope)
    assert [request["path"] for request in provider_http["requests"]] == [
        "/v1/web/search"
    ]
    assert not provider_http["fallbacks"]


def test_transport_reset_is_safe_and_does_not_fall_back(provider_http, caplog):
    provider_http["mode"] = "reset"
    envelope = invoke(query=QUERY)
    assert "Context.dev" in text(envelope) and "request failed" in text(envelope)
    assert_private_error_safe(envelope, caplog)
    assert not provider_http["fallbacks"]


def test_response_is_bounded_before_parsing(provider_http):
    provider_http["body"] = b" " * (5 * 1024 * 1024 + 1)
    envelope = invoke(query=QUERY)
    assert "Context.dev" in text(envelope) and "invalid" in text(envelope).lower()
    assert not provider_http["fallbacks"]


def test_stalled_body_obeys_native_network_timeout(provider_http, caplog):
    provider_http["mode"] = "stall"
    start = time.monotonic()
    envelope = invoke(query=QUERY)
    elapsed = time.monotonic() - start
    assert 25 <= elapsed < 35
    assert "Context.dev" in text(envelope) and "timed out" in text(envelope)
    assert_private_error_safe(envelope, caplog)
    assert not provider_http["fallbacks"]


def test_trickling_body_cannot_extend_the_read_budget(provider_http, caplog):
    provider_http.update(mode="trickle", body=b" " * 10000)
    start = time.monotonic()
    envelope = invoke(query=QUERY)
    elapsed = time.monotonic() - start
    assert 25 <= elapsed < 35
    assert "Context.dev" in text(envelope) and "timed out" in text(envelope)
    assert_private_error_safe(envelope, caplog)
    assert not provider_http["fallbacks"]


@pytest.mark.parametrize("query", ["", "  ", "x" * 501, "😀" * 501, 123])
def test_invalid_query_is_not_sent(provider_http, query):
    envelope = invoke(query=query)
    assert "query" in text(envelope).lower() and "invalid" in text(envelope).lower()
    assert not provider_http["requests"]
    assert not provider_http["fallbacks"]


def test_negative_result_count_is_not_sent(provider_http):
    envelope = invoke(query=QUERY, max_results=-1)
    assert "result" in text(envelope).lower() and "invalid" in text(envelope).lower()
    assert not provider_http["requests"]
    assert not provider_http["fallbacks"]


def test_malformed_native_count_keeps_framework_error_semantics(provider_http):
    with pytest.raises(ToolExecutionException, match="invalid literal") as caught:
        invoke(query=QUERY, max_results="not-an-integer")
    assert KEY not in "".join(traceback.format_exception(caught.value))
    assert not provider_http["requests"]
    assert not provider_http["fallbacks"]


@pytest.mark.parametrize(
    "key", [None, "", "private\ncredential", "private😀credential"]
)
def test_invalid_secret_is_not_sent(provider_http, monkeypatch, caplog, key):
    if key is None:
        monkeypatch.delenv("CONTEXT_DEV_API_KEY", raising=False)
    else:
        monkeypatch.setenv("CONTEXT_DEV_API_KEY", key)
    envelope = invoke(query=QUERY)
    assert "CONTEXT_DEV_API_KEY" in text(envelope)
    assert "private" not in json.dumps(envelope) + caplog.text
    assert not provider_http["requests"]
    assert not provider_http["fallbacks"]


def test_unicode_query_uses_codepoints(provider_http):
    envelope = invoke(query="😀" * 500, max_results=1)
    assert envelope["chunks"][1]["items"][0]["url"] == ROW["url"]
    assert len(provider_http["requests"][0]["body"]["query"]) == 500


def test_async_native_toolpack_preserves_event_loop_progress(provider_http):
    provider_http["mode"] = "gate"

    async def run() -> Tuple[Dict[str, Any], bool]:
        pack = ToolPack([web_tools.make_web_search()])
        task = asyncio.create_task(
            pack.async_execute(resource_name="web_search", query=QUERY, max_results=1)
        )
        try:
            received = await asyncio.wait_for(
                asyncio.to_thread(provider_http["request_received"].wait, 5),
                timeout=6,
            )
            assert received

            async def observe_pending_request() -> bool:
                return not task.done()

            progressed = await asyncio.create_task(observe_pending_request())
        finally:
            provider_http["release_response"].set()
        return json.loads(await asyncio.wait_for(task, timeout=5)), progressed

    envelope, progressed = asyncio.run(run())
    assert progressed
    assert envelope["chunks"][1]["items"][0]["snippet"] == "Verified passage"
    assert not provider_http["fallbacks"]
