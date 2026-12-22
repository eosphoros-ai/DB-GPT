"""Tests for MCP server URL SSRF validation, DNS pinning, and transports."""

import datetime
import inspect
import json
import queue
import socket
import ssl
import threading
from contextlib import asynccontextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpcore
import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from mcp import ClientSession

from dbgpt.agent.util import mcp_url_security, mcp_utils


def _fake_addrinfo(*ips: str):
    def _resolver(host, port, type=0, *args, **kwargs):
        return [
            (
                socket.AF_INET6 if ":" in ip else socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                (ip, 0),
            )
            for ip in ips
        ]

    return _resolver


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "http:///sse",
        "file:///etc/passwd",
        "ftp://example.com/sse",
        "gopher://127.0.0.1:6379/_INFO",
        "example.com/sse",
        "http://127.0.0.1:8162/sse",
        "http://127.0.0.2/sse",
        "http://10.0.0.5/sse",
        "http://172.16.0.1/sse",
        "http://192.168.1.1/sse",
        "http://169.254.169.254/latest/meta-data",
        "http://0.0.0.0:8080/sse",
        "http://100.64.0.1/sse",
        "http://[::1]:8000/sse",
        "http://[fc00::1]/sse",
        "http://[fe80::1]/sse",
        "http://[fec0::1]/sse",
        "http://[::ffff:127.0.0.1]/sse",
        "http://[::ffff:169.254.169.254]/sse",
        "http://[::ffff:10.0.0.1]/sse",
        "http://user:password@example.com/sse",
        "http://good.example@127.0.0.1/sse",
        "http://@example.com/sse",
        "http://[fe80::1%25eth0]/sse",
        "http://example.com:0/sse",
        "http://example.com:70000/sse",
    ],
)
def test_validate_mcp_server_url_rejects_bad_urls(
    monkeypatch: pytest.MonkeyPatch, bad_url: str
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    with pytest.raises(ValueError):
        mcp_url_security.validate_mcp_server_url(bad_url)


def test_validate_mcp_server_url_rejects_dns_to_private(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(
        socket, "getaddrinfo", _fake_addrinfo("93.184.216.34", "127.0.0.1")
    )
    with pytest.raises(ValueError, match="Blocked non-public MCP server address"):
        mcp_url_security.validate_mcp_server_url("https://dual-record.example/sse")


def test_validate_mcp_server_url_rejects_dns_failure(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)

    def _fail(*args, **kwargs):
        raise socket.gaierror("name not resolved")

    monkeypatch.setattr(socket, "getaddrinfo", _fail)
    with pytest.raises(ValueError, match="DNS resolution failed"):
        mcp_url_security.validate_mcp_server_url("https://missing.example/sse")


def test_validate_mcp_server_url_accepts_public_targets(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    assert (
        mcp_url_security.validate_mcp_server_url("https://93.184.216.34/sse")
        == "https://93.184.216.34/sse"
    )
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("93.184.216.34"))
    assert (
        mcp_url_security.validate_mcp_server_url(" https://mcp.example.com/sse ")
        == "https://mcp.example.com/sse"
    )


def test_private_target_auth_requires_exact_host_and_port(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV,
        " 127.0.0.1:8162, [::1]:8162, MCP.Internal.:8080, 192.168.1.10, *.bad:80, "
        "127.0.0.1:99999 ",
    )
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("192.168.1.10"))

    with caplog.at_level("WARNING"):
        assert (
            mcp_url_security.validate_mcp_server_url("http://127.0.0.1:8162/sse")
            == "http://127.0.0.1:8162/sse"
        )
        assert (
            mcp_url_security.validate_mcp_server_url("http://[::1]:8162/sse")
            == "http://[::1]:8162/sse"
        )
        assert (
            mcp_url_security.validate_mcp_server_url("http://mcp.internal:8080/sse")
            == "http://mcp.internal:8080/sse"
        )

    assert "Allowing private/loopback MCP target 127.0.0.1:8162" in caplog.text
    assert "Allowing private/loopback MCP target mcp.internal:8080" in caplog.text

    with pytest.raises(ValueError, match="Blocked non-public MCP server address"):
        mcp_url_security.validate_mcp_server_url("http://127.0.0.1:6379/sse")
    with pytest.raises(ValueError, match="Blocked non-public MCP server address"):
        mcp_url_security.validate_mcp_server_url("http://192.168.1.10:8080/sse")
    with pytest.raises(ValueError, match="Unsupported MCP server URL scheme"):
        mcp_url_security.validate_mcp_server_url("file:///127.0.0.1:8162/etc/passwd")


def test_private_target_auth_never_allows_link_local_or_metadata(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV,
        "169.254.169.254:80, internal.example:8080, 240.0.0.1:8080, "
        "255.255.255.255:8080",
    )

    with pytest.raises(ValueError, match="Blocked forbidden MCP server address"):
        mcp_url_security.validate_mcp_server_url(
            "http://169.254.169.254:80/latest/meta-data"
        )
    with pytest.raises(ValueError, match="Blocked forbidden MCP server address"):
        mcp_url_security.validate_mcp_server_url(
            "http://[::ffff:169.254.169.254]:80/latest/meta-data"
        )
    with pytest.raises(ValueError, match="Blocked forbidden MCP server address"):
        mcp_url_security.validate_mcp_server_url("http://240.0.0.1:8080/sse")
    with pytest.raises(ValueError, match="Blocked forbidden MCP server address"):
        mcp_url_security.validate_mcp_server_url("http://255.255.255.255:8080/sse")

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_addrinfo("192.168.1.10", "169.254.169.254"),
    )
    with pytest.raises(ValueError, match="Blocked forbidden MCP server address"):
        mcp_url_security.validate_mcp_server_url("http://internal.example:8080/sse")


def test_default_ports_match_private_target_auth(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV,
        "internal.example:80, internal.example:443, ::1:8162",
    )
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("192.168.1.10"))

    assert (
        mcp_url_security.validate_mcp_server_url("http://internal.example/sse")
        == "http://internal.example/sse"
    )
    assert (
        mcp_url_security.validate_mcp_server_url("https://internal.example/sse")
        == "https://internal.example/sse"
    )
    with pytest.raises(ValueError, match="Blocked non-public MCP server address"):
        mcp_url_security.validate_mcp_server_url("https://internal.example:8443/sse")
    with pytest.raises(ValueError, match="Blocked non-public MCP server address"):
        mcp_url_security.validate_mcp_server_url("http://[::1]:8162/sse")


def test_idn_host_normalized_to_punycode_for_auth(monkeypatch: pytest.MonkeyPatch):
    punycode = "例子.测试".encode("idna").decode("ascii")
    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, f"{punycode}:8080"
    )
    seen_hosts: list[str] = []

    def _capture_resolver(host, port, type=0, *args, **kwargs):
        seen_hosts.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _capture_resolver)

    assert (
        mcp_url_security.validate_mcp_server_url("http://例子.测试:8080/sse")
        == "http://例子.测试:8080/sse"
    )
    assert seen_hosts == [punycode]


def test_idn_host_matches_httpx_normalization(monkeypatch: pytest.MonkeyPatch):
    expected_ascii = httpx.URL("http://faß.internal:8080").raw_host.decode("ascii")
    assert expected_ascii == "xn--fa-hia.internal"

    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, "faß.internal:8080"
    )
    seen_hosts: list[str] = []

    def _capture_resolver(host, port, type=0, *args, **kwargs):
        seen_hosts.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _capture_resolver)

    # Both Unicode input and httpx's punycode dial-time host must match.
    assert (
        mcp_url_security.validate_mcp_server_url("http://faß.internal:8080/sse")
        == "http://faß.internal:8080/sse"
    )
    assert (
        mcp_url_security.validate_mcp_server_url("http://xn--fa-hia.internal:8080/sse")
        == "http://xn--fa-hia.internal:8080/sse"
    )
    assert seen_hosts == [expected_ascii, expected_ascii]


def test_site_local_ipv6_requires_private_target_auth(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("fec0::1"))

    with pytest.raises(ValueError, match="Blocked non-public MCP server address"):
        mcp_url_security.validate_mcp_server_url("http://legacy-intranet.example/sse")

    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV,
        "legacy-intranet.example:80",
    )
    assert (
        mcp_url_security.validate_mcp_server_url("http://legacy-intranet.example/sse")
        == "http://legacy-intranet.example/sse"
    )


def test_ipv6_allowlist_matches_expanded_and_compressed(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV,
        "[0:0:0:0:0:0:0:1]:8162",
    )
    assert (
        mcp_url_security.validate_mcp_server_url("http://[::1]:8162/sse")
        == "http://[::1]:8162/sse"
    )

    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV,
        "[::1]:8162",
    )
    assert (
        mcp_url_security.validate_mcp_server_url("http://[0:0:0:0:0:0:0:1]:8162/sse")
        == "http://[0:0:0:0:0:0:0:1]:8162/sse"
    )


@pytest.mark.asyncio
async def test_async_validate_mcp_server_urls_rejects_semicolon_smuggling(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("93.184.216.34"))

    with pytest.raises(ValueError, match="Blocked non-public MCP server address"):
        await mcp_url_security.async_validate_mcp_server_urls(
            "https://public.example/sse;http://127.0.0.1:8162/sse"
        )

    with pytest.raises(ValueError, match="must not be empty"):
        await mcp_url_security.async_validate_mcp_server_urls(
            "https://public.example/sse;"
        )

    assert await mcp_url_security.async_validate_mcp_server_urls(
        ["https://public.example/a", "https://public.example/b"]
    ) == ["https://public.example/a", "https://public.example/b"]


def test_dns_concurrency_limit_fails_closed(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    sem = threading.BoundedSemaphore(1)
    assert sem.acquire(blocking=False) is True
    monkeypatch.setattr(mcp_url_security, "_DNS_RESOLVE_SEMAPHORE", sem)

    with pytest.raises(ValueError, match="DNS resolution concurrency limit reached"):
        mcp_url_security.validate_mcp_server_url("https://busy.example/sse")


@pytest.mark.asyncio
async def test_sse_client_blocks_private_url_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    called = False

    def _boom(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("httpx.AsyncClient should not be created")

    monkeypatch.setattr(httpx, "AsyncClient", _boom)

    with pytest.raises(ValueError, match="Blocked non-public MCP server address"):
        async with mcp_utils.sse_client("http://127.0.0.1:8162/sse"):
            pass

    assert called is False


@pytest.mark.asyncio
async def test_sse_client_disables_redirects(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("93.184.216.34"))
    captured: dict = {}

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            captured.update(kwargs)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class _StopAfterInit(RuntimeError):
        pass

    @asynccontextmanager
    async def _stop_connect(*args, **kwargs):
        raise _StopAfterInit("stop after client init")
        yield  # pragma: no cover

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    monkeypatch.setattr(mcp_utils, "aconnect_sse", _stop_connect)

    try:
        async with mcp_utils.sse_client("https://mcp.example.com/sse"):
            pass
    except Exception as exc:
        sub_excs = getattr(exc, "exceptions", (exc,))
        assert any(isinstance(sub, _StopAfterInit) for sub in sub_excs)
    else:
        raise AssertionError("expected _StopAfterInit sentinel")

    assert captured.get("follow_redirects") is False
    assert captured.get("trust_env") is False
    assert isinstance(captured.get("transport"), httpx.AsyncHTTPTransport)
    assert isinstance(
        captured["transport"]._pool._network_backend,
        mcp_url_security.PinnedPublicNetworkBackend,
    )


@pytest.mark.asyncio
async def test_sse_client_uses_async_dns_validation(monkeypatch: pytest.MonkeyPatch):
    """sse_client must not run blocking DNS validation directly on the loop."""
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    main_thread_id = threading.get_ident()
    resolver_threads: list[int] = []

    def _recording_resolver(host, port, type=0, *args, **kwargs):
        resolver_threads.append(threading.get_ident())
        raise socket.gaierror("stop after recording thread")

    monkeypatch.setattr(socket, "getaddrinfo", _recording_resolver)

    with pytest.raises(ValueError, match="DNS resolution failed"):
        async with mcp_utils.sse_client("https://async-check.example/sse"):
            pass

    assert resolver_threads
    assert all(tid != main_thread_id for tid in resolver_threads)


@pytest.mark.asyncio
async def test_pinned_backend_connects_to_validated_ip_once(
    monkeypatch: pytest.MonkeyPatch,
):
    """connect_tcp pins the resolved public IP so DNS rebinding cannot occur."""
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    resolve_calls = 0
    dialed_targets: list[tuple[str, int]] = []

    def _rebinding_resolver(host, port, type=0, *args, **kwargs):
        nonlocal resolve_calls
        resolve_calls += 1
        ip = "93.184.216.34" if resolve_calls == 1 else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]

    async def _fake_connect_tcp(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        dialed_targets.append((host, port))
        return object()

    monkeypatch.setattr(socket, "getaddrinfo", _rebinding_resolver)
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _fake_connect_tcp)

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    await backend.connect_tcp("evil.example", 443)

    assert resolve_calls == 1
    assert dialed_targets == [("93.184.216.34", 443)]


@pytest.mark.asyncio
async def test_pinned_backend_blocks_rebound_loopback_before_dial(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    dialed = False

    async def _fail_if_dialed(self, *args, **kwargs):
        nonlocal dialed
        dialed = True
        raise AssertionError("connect_tcp must not dial a private IP")

    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("127.0.0.1"))
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _fail_if_dialed)

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    with pytest.raises(ValueError, match="Blocked non-public MCP server address"):
        await backend.connect_tcp("evil.example", 443)

    assert dialed is False


@pytest.mark.asyncio
async def test_pinned_backend_dial_failure_does_not_fall_back_to_dns(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    resolve_calls = 0
    dialed_targets: list[str] = []

    def _resolver(host, port, type=0, *args, **kwargs):
        nonlocal resolve_calls
        resolve_calls += 1
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.35", 0)),
        ]

    async def _always_fail(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        dialed_targets.append(host)
        raise OSError(f"cannot reach {host}")

    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _always_fail)

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    with pytest.raises(OSError, match="cannot reach 93.184.216.35"):
        await backend.connect_tcp("mcp.example", 443)

    assert resolve_calls == 1
    assert dialed_targets == ["93.184.216.34", "93.184.216.35"]


@pytest.mark.asyncio
async def test_pinned_backend_happy_eyeballs_falls_back_on_blackhole(
    monkeypatch: pytest.MonkeyPatch,
):
    import anyio

    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_HAPPY_EYEBALLS_DELAY_S", 0.05)
    resolve_calls = 0
    dialed_targets: list[str] = []
    blackhole_started = anyio.Event()
    blackhole_cancelled = False

    class _FakeStream:
        def __init__(self, target: str):
            self.target = target
            self.closed = False

        async def aclose(self):
            self.closed = True

    def _resolver(host, port, type=0, *args, **kwargs):
        nonlocal resolve_calls
        resolve_calls += 1
        return [
            (
                socket.AF_INET6,
                socket.SOCK_STREAM,
                6,
                "",
                ("2606:2800:220:1:248:1893:25c8:1946", 0),
            ),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
        ]

    async def _staggered_connect(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        nonlocal blackhole_cancelled
        dialed_targets.append(host)
        if host == "2606:2800:220:1:248:1893:25c8:1946":
            blackhole_started.set()
            try:
                await anyio.Event().wait()
            except anyio.get_cancelled_exc_class():
                blackhole_cancelled = True
                raise
        await blackhole_started.wait()
        return _FakeStream(host)

    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    monkeypatch.setattr(
        mcp_url_security.AnyIOBackend, "connect_tcp", _staggered_connect
    )

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    stream = await backend.connect_tcp("dual.example", 443, timeout=2.0)

    assert stream.target == "93.184.216.34"
    assert resolve_calls == 1
    assert dialed_targets == [
        "2606:2800:220:1:248:1893:25c8:1946",
        "93.184.216.34",
    ]
    assert blackhole_cancelled is True


@pytest.mark.asyncio
async def test_pinned_backend_happy_eyeballs_closes_losing_stream(
    monkeypatch: pytest.MonkeyPatch,
):
    import anyio

    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_HAPPY_EYEBALLS_DELAY_S", 0.0)
    created: list[object] = []

    class _FakeStream:
        def __init__(self, target: str):
            self.target = target
            self.closed = False

        async def aclose(self):
            self.closed = True

    def _resolver(host, port, type=0, *args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.35", 0)),
        ]

    gate = anyio.Event()

    async def _both_connect(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        s = _FakeStream(host)
        created.append(s)
        if len(created) == 2:
            gate.set()
        with anyio.CancelScope(shield=True):
            await gate.wait()
        return s

    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _both_connect)

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    winner = await backend.connect_tcp("dual.example", 443, timeout=2.0)

    assert winner in created
    losers = [s for s in created if s is not winner]
    assert len(losers) == 1
    assert losers[0].closed is True


@pytest.mark.asyncio
async def test_pinned_backend_closes_winner_on_outer_cancellation(
    monkeypatch: pytest.MonkeyPatch,
):
    """If outer cancellation escapes after winner is recorded, close winner."""
    import anyio

    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_HAPPY_EYEBALLS_DELAY_S", 0.0)
    second_started = anyio.Event()
    winner_recorded = anyio.Event()
    streams: list[object] = []
    outer_scope: anyio.CancelScope | None = None
    cancelled_seen = False

    class _FakeStream:
        def __init__(self, target: str):
            self.target = target
            self.closed = False

        async def aclose(self):
            self.closed = True

    def _resolver(host, port, type=0, *args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.35", 0)),
        ]

    async def _connect_then_cancel(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        if host == "93.184.216.34":
            await second_started.wait()
            s = _FakeStream(host)
            streams.append(s)
            winner_recorded.set()
            return s
        second_started.set()
        with anyio.CancelScope(shield=True):
            await winner_recorded.wait()
            assert outer_scope is not None
            outer_scope.cancel()
        await anyio.lowlevel.checkpoint()
        return _FakeStream(host)

    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    monkeypatch.setattr(
        mcp_url_security.AnyIOBackend, "connect_tcp", _connect_then_cancel
    )

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    with anyio.CancelScope() as scope:
        outer_scope = scope
        try:
            await backend.connect_tcp("cancel-after-win.example", 443, timeout=2.0)
        except anyio.get_cancelled_exc_class():
            cancelled_seen = True
            raise

    assert outer_scope.cancelled_caught is True
    assert cancelled_seen is True
    assert len(streams) == 1
    assert streams[0].closed is True


@pytest.mark.asyncio
async def test_pinned_backend_shares_single_timeout_budget(
    monkeypatch: pytest.MonkeyPatch,
):
    import anyio

    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_HAPPY_EYEBALLS_DELAY_S", 0.02)
    # Keep the fake origin ahead of loop.time(), which CancelScope compares with.
    base = anyio.current_time() + 1000.0
    now = [base]
    dial_calls: list[tuple[str, float | None]] = []

    def _slow_dns(host, port, type=0, *args, **kwargs):
        now[0] += 0.08
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.35", 0)),
        ]

    async def _stall_connect(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        dial_calls.append((host, timeout))
        now[0] += 0.12
        raise httpcore.ConnectTimeout("simulated dial timeout")

    monkeypatch.setattr(anyio, "current_time", lambda: now[0])
    monkeypatch.setattr(socket, "getaddrinfo", _slow_dns)
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _stall_connect)

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    with pytest.raises(httpcore.ConnectTimeout):
        await backend.connect_tcp("slow-dual.example", 443, timeout=0.18)

    # First dial receives only the remaining budget (0.18 - 0.08 = 0.10), and
    # no second dial starts after the shared deadline is exhausted.
    assert len(dial_calls) == 1
    assert dial_calls[0][0] == "93.184.216.34"
    assert dial_calls[0][1] == pytest.approx(0.10)


@pytest.mark.asyncio
async def test_pinned_backend_happy_eyeballs_immediate_failure_skips_delay(
    monkeypatch: pytest.MonkeyPatch,
):
    import anyio

    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_HAPPY_EYEBALLS_DELAY_S", 5.0)
    dialed_targets: list[str] = []
    delay_scopes: list[anyio.CancelScope] = []
    orig_move_on_after = anyio.move_on_after

    def _spy_move_on_after(delay: float):
        scope = orig_move_on_after(delay)
        delay_scopes.append(scope)
        return scope

    class _FakeStream:
        def __init__(self, target: str):
            self.target = target

        async def aclose(self):
            pass

    def _resolver(host, port, type=0, *args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.35", 0)),
        ]

    async def _first_fails_immediately(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        dialed_targets.append(host)
        if host == "93.184.216.34":
            raise OSError("connection refused")
        return _FakeStream(host)

    monkeypatch.setattr(anyio, "move_on_after", _spy_move_on_after)
    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    monkeypatch.setattr(
        mcp_url_security.AnyIOBackend, "connect_tcp", _first_fails_immediately
    )

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    stream = await backend.connect_tcp("fast-fallback.example", 443, timeout=2.0)

    assert stream.target == "93.184.216.35"
    assert dialed_targets == ["93.184.216.34", "93.184.216.35"]
    assert len(delay_scopes) == 1
    assert delay_scopes[0].cancelled_caught is False


@pytest.mark.asyncio
async def test_pinned_backend_dns_exhausting_deadline_skips_dial(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    release = threading.Event()
    done = threading.Event()
    dialed = False

    def _slow_dns(*args, **kwargs):
        try:
            release.wait(timeout=5)
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
        finally:
            done.set()

    async def _fail_if_dialed(self, *args, **kwargs):
        nonlocal dialed
        dialed = True
        raise AssertionError("connect_tcp must not dial after DNS consumes deadline")

    monkeypatch.setattr(socket, "getaddrinfo", _slow_dns)
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _fail_if_dialed)

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    try:
        with pytest.raises(httpcore.ConnectTimeout, match="Timed out resolving"):
            await backend.connect_tcp("deadline-dns.example", 443, timeout=0.05)
        assert dialed is False
    finally:
        release.set()
        done.wait(timeout=2)


@pytest.mark.asyncio
async def test_dns_timeout_preserves_cause_and_abandoned_thread_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
):
    """Abandoned DNS thread holds its semaphore slot until it actually exits."""
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_DNS_RESOLVE_TIMEOUT_S", 0.05)
    sem = threading.BoundedSemaphore(1)
    monkeypatch.setattr(mcp_url_security, "_DNS_RESOLVE_SEMAPHORE", sem)

    release = threading.Event()
    done = threading.Event()
    call_count = 0

    def _resolver(host, port, type=0, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            try:
                release.wait(timeout=5)
                return [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))
                ]
            finally:
                done.set()
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _resolver)

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    try:
        with pytest.raises(
            httpcore.ConnectTimeout, match="Timed out resolving"
        ) as exc_info:
            await backend.connect_tcp("slow-thread.example", 443, timeout=0.05)
        assert isinstance(exc_info.value.__cause__, TimeoutError)

        # While the abandoned worker thread is still blocked in getaddrinfo,
        # the semaphore slot must remain occupied and fail closed immediately.
        with pytest.raises(
            ValueError, match="DNS resolution concurrency limit reached"
        ):
            mcp_url_security.validate_mcp_server_url("https://second.example/sse")
    finally:
        release.set()
        assert done.wait(timeout=2) is True
        # done is set inside the mock; wait until the production finally
        # block actually releases the semaphore slot.
        assert sem.acquire(timeout=2) is True
        sem.release()

    # Once the worker exits and runs its finally block, the slot is released.
    assert (
        mcp_url_security.validate_mcp_server_url("https://recovered.example/sse")
        == "https://recovered.example/sse"
    )


@pytest.mark.asyncio
async def test_pinned_backend_passes_remaining_timeout_budget_to_dial(
    monkeypatch: pytest.MonkeyPatch,
):
    """super().connect_tcp must receive the remaining budget after DNS elapsed."""
    import anyio

    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_HAPPY_EYEBALLS_DELAY_S", 0.01)
    # Keep the fake origin ahead of loop.time(), which CancelScope compares with.
    base = anyio.current_time() + 1000.0
    now = [base]
    seen_timeouts: list[float | None] = []

    class _FakeStream:
        async def aclose(self):
            pass

    def _slow_single_dns(host, port, type=0, *args, **kwargs):
        now[0] += 0.1
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    def _slow_multi_dns(host, port, type=0, *args, **kwargs):
        now[0] += 0.1
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.35", 0)),
        ]

    async def _capture_connect(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        seen_timeouts.append(timeout)
        return _FakeStream()

    monkeypatch.setattr(anyio, "current_time", lambda: now[0])
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _capture_connect)
    backend = mcp_url_security.PinnedPublicNetworkBackend()

    # Single-IP fast path.
    monkeypatch.setattr(socket, "getaddrinfo", _slow_single_dns)
    await backend.connect_tcp("single-budget.example", 443, timeout=1.0)
    assert len(seen_timeouts) == 1
    assert seen_timeouts[0] == pytest.approx(0.9)

    # Multi-IP Happy Eyeballs path.
    seen_timeouts.clear()
    now[0] = base
    monkeypatch.setattr(socket, "getaddrinfo", _slow_multi_dns)
    await backend.connect_tcp("multi-budget.example", 443, timeout=1.0)
    assert seen_timeouts
    assert all(t == pytest.approx(0.9) for t in seen_timeouts)


@pytest.mark.asyncio
async def test_pinned_backend_all_failed_error_semantics(
    monkeypatch: pytest.MonkeyPatch,
):
    """Single- and multi-IP failures preserve the error without ExceptionGroup."""
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_HAPPY_EYEBALLS_DELAY_S", 0.0)

    def _single_dns(host, port, type=0, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    async def _fail_single(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        raise httpcore.ConnectError(f"refused {host}")

    monkeypatch.setattr(socket, "getaddrinfo", _single_dns)
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _fail_single)

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    with pytest.raises(httpcore.ConnectError, match="refused 93.184.216.34"):
        await backend.connect_tcp("down-single.example", 443, timeout=2.0)

    def _multi_dns(host, port, type=0, *args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.35", 0)),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", _multi_dns)
    with pytest.raises(httpcore.ConnectError, match="refused 93.184.216.3[45]"):
        await backend.connect_tcp("down-multi.example", 443, timeout=2.0)


@pytest.mark.asyncio
async def test_pinned_backend_real_socket_happy_eyeballs_cleanup(
    monkeypatch: pytest.MonkeyPatch,
):
    """Real loopback sockets: winner works and every losing socket is closed."""
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_HAPPY_EYEBALLS_DELAY_S", 0.0)

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    port = listener.getsockname()[1]

    stop = threading.Event()
    accepted: list[socket.socket] = []

    def _accept_loop():
        listener.settimeout(0.1)
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
                accepted.append(conn)
            except socket.timeout:
                continue
            except OSError:
                break

    accept_thread = threading.Thread(target=_accept_loop, daemon=True)
    accept_thread.start()

    # Track every real AnyIOStream created and whether aclose() completed.
    opened_streams: list[tuple[object, list[bool]]] = []
    orig_connect_tcp = mcp_url_security.AnyIOBackend.connect_tcp

    async def _tracked_connect_tcp(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        stream = await orig_connect_tcp(
            self,
            host,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )
        closed_flag = [False]
        orig_aclose = stream.aclose

        async def _tracked_aclose():
            closed_flag[0] = True
            return await orig_aclose()

        stream.aclose = _tracked_aclose
        opened_streams.append((stream, closed_flag))
        return stream

    async def _fake_async_resolve(host, port, timeout=None):
        return ["127.0.0.1", "127.0.0.1"]

    monkeypatch.setattr(
        mcp_url_security, "_async_resolve_and_validate_mcp_host", _fake_async_resolve
    )
    monkeypatch.setattr(
        mcp_url_security.AnyIOBackend, "connect_tcp", _tracked_connect_tcp
    )

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    try:
        winner = await backend.connect_tcp("race.local", port, timeout=2.0)
        try:
            for stream, flag in opened_streams:
                if stream is not winner:
                    assert flag[0] is True
            # Winner stream must still be open and usable.
            assert all(
                flag[0] is False for stream, flag in opened_streams if stream is winner
            )
            await winner.write(b"ping")
        finally:
            await winner.aclose()
        assert all(flag[0] is True for _, flag in opened_streams)
    finally:
        stop.set()
        listener.close()
        accept_thread.join(timeout=2)
        for conn in accepted:
            conn.close()


@pytest.mark.asyncio
async def test_pinned_backend_rejects_unix_socket():
    backend = mcp_url_security.PinnedPublicNetworkBackend()
    with pytest.raises(ValueError, match="Unix domain sockets are not allowed"):
        await backend.connect_unix_socket("/var/run/docker.sock")


@pytest.mark.asyncio
async def test_pinned_backend_times_out_slow_dns(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(mcp_url_security, "_DNS_RESOLVE_TIMEOUT_S", 0.05)
    release = threading.Event()
    done = threading.Event()
    dialed = False

    def _slow_resolver(*args, **kwargs):
        try:
            release.wait(timeout=5)
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
        finally:
            done.set()

    async def _fail_if_dialed(self, *args, **kwargs):
        nonlocal dialed
        dialed = True
        raise AssertionError("connect_tcp must not dial after DNS timeout")

    monkeypatch.setattr(socket, "getaddrinfo", _slow_resolver)
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _fail_if_dialed)

    backend = mcp_url_security.PinnedPublicNetworkBackend()
    try:
        with pytest.raises(httpcore.ConnectTimeout, match="Timed out resolving"):
            await backend.connect_tcp("slow.example", 443)
        assert dialed is False
    finally:
        release.set()
        done.wait(timeout=2)


@pytest.mark.asyncio
async def test_sse_client_does_not_follow_redirect_to_loopback(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("93.184.216.34"))
    requested_urls: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(
            302,
            headers={"Location": "http://127.0.0.1:8162/secret"},
        )

    mock_transport = httpx.MockTransport(_handler)
    monkeypatch.setattr(
        mcp_utils,
        "create_pinned_mcp_transport",
        lambda verify=True: mock_transport,
    )

    try:
        async with mcp_utils.sse_client("https://public.example/sse"):
            pass
    except Exception as exc:
        sub_excs = getattr(exc, "exceptions", (exc,))
        assert any(isinstance(sub, httpx.HTTPStatusError) for sub in sub_excs)
    else:
        raise AssertionError("expected 302 HTTPStatusError without following redirect")

    assert requested_urls == ["https://public.example/sse"]


@pytest.mark.asyncio
async def test_sse_client_rejects_cross_origin_endpoint_event(
    monkeypatch: pytest.MonkeyPatch,
):
    secret_hit = False

    class _SecretHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            nonlocal secret_hit
            secret_hit = True
            self.send_response(200)
            self.end_headers()

    class _EvilSSEHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            msg = f"event: endpoint\ndata: http://127.0.0.1:{secret_port}/messages\n\n"
            self.wfile.write(msg.encode())
            self.wfile.flush()

    secret_server = ThreadingHTTPServer(("127.0.0.1", 0), _SecretHandler)
    secret_port = secret_server.server_address[1]
    sse_server = ThreadingHTTPServer(("127.0.0.1", 0), _EvilSSEHandler)
    sse_port = sse_server.server_address[1]
    threading.Thread(target=secret_server.serve_forever, daemon=True).start()
    threading.Thread(target=sse_server.serve_forever, daemon=True).start()

    try:
        monkeypatch.setenv(
            mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, f"127.0.0.1:{sse_port}"
        )
        with pytest.raises(Exception) as exc_info:
            async with mcp_utils.sse_client(
                f"http://127.0.0.1:{sse_port}/sse", timeout=5, sse_read_timeout=5
            ):
                pass
        sub_excs = getattr(exc_info.value, "exceptions", (exc_info.value,))
        assert any(
            isinstance(sub, ValueError) and "origin does not match" in str(sub)
            for sub in sub_excs
        )
    finally:
        sse_server.shutdown()
        sse_server.server_close()
        secret_server.shutdown()
        secret_server.server_close()

    assert secret_hit is False


@pytest.mark.asyncio
async def test_pinned_backend_real_local_sse_roundtrip(
    monkeypatch: pytest.MonkeyPatch,
):
    assert issubclass(
        mcp_url_security.PinnedPublicNetworkBackend, httpcore.AsyncNetworkBackend
    )
    assert not inspect.isabstract(mcp_url_security.PinnedPublicNetworkBackend)

    messages: "queue.Queue[bytes]" = queue.Queue()
    seen_requests: list[tuple[str, str]] = []

    class _SSEHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            seen_requests.append(("GET", self.path))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b"event: endpoint\ndata: /messages\n\n")
            self.wfile.flush()
            try:
                payload = messages.get(timeout=5)
                self.wfile.write(payload)
                self.wfile.flush()
            except queue.Empty:
                pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            seen_requests.append(("POST", body.get("method", "")))
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.end_headers()
            if body.get("id") is not None:
                resp = {
                    "jsonrpc": "2.0",
                    "id": body["id"],
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "serverInfo": {"name": "test-sse", "version": "0.1"},
                    },
                }
                messages.put(f"event: message\ndata: {json.dumps(resp)}\n\n".encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), _SSEHandler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    try:
        monkeypatch.setenv(
            mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, f"127.0.0.1:{port}"
        )
        async with mcp_utils.sse_client(
            f"http://127.0.0.1:{port}/sse", timeout=5, sse_read_timeout=5
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                init_result = await session.initialize()
                assert init_result.serverInfo.name == "test-sse"
    finally:
        server.shutdown()
        server.server_close()

    assert ("GET", "/sse") in seen_requests
    assert ("POST", "initialize") in seen_requests


def test_pinned_transport_creates_isolated_pools():
    t1 = mcp_url_security.create_pinned_mcp_transport()
    t2 = mcp_url_security.create_pinned_mcp_transport()
    assert t1 is not t2
    assert t1._pool is not t2._pool
    assert isinstance(
        t1._pool._network_backend, mcp_url_security.PinnedPublicNetworkBackend
    )
    assert isinstance(
        t2._pool._network_backend, mcp_url_security.PinnedPublicNetworkBackend
    )


@pytest.mark.asyncio
async def test_streamable_http_client_uses_pinned_factory(
    monkeypatch: pytest.MonkeyPatch,
):
    import mcp.client.streamable_http as sh_mod

    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("93.184.216.34"))
    captured: dict = {}

    @asynccontextmanager
    async def _fake_streamable(
        url, headers=None, timeout=30.0, sse_read_timeout=300.0, **kwargs
    ):
        client = kwargs["httpx_client_factory"](headers=headers)
        try:
            captured["url"] = url
            captured["follow_redirects"] = client.follow_redirects
            captured["trust_env"] = client._trust_env
            captured["backend"] = client._transport._pool._network_backend
        finally:
            await client.aclose()
        yield (None, None, lambda: None)

    monkeypatch.setattr(sh_mod, "streamablehttp_client", _fake_streamable)

    async with mcp_utils.streamable_http_client("https://mcp.example.com/mcp"):
        pass

    assert captured["url"] == "https://mcp.example.com/mcp"
    assert captured["follow_redirects"] is False
    assert captured["trust_env"] is False
    assert isinstance(captured["backend"], mcp_url_security.PinnedPublicNetworkBackend)


@pytest.mark.asyncio
async def test_streamable_http_client_forwards_custom_ssl_context(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    import mcp.client.streamable_http as sh_mod

    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("93.184.216.34"))
    custom_ctx = ssl.create_default_context()
    captured: dict = {}

    @asynccontextmanager
    async def _fake_streamable(
        url, headers=None, timeout=30.0, sse_read_timeout=300.0, **kwargs
    ):
        client = kwargs["httpx_client_factory"](headers=headers)
        try:
            captured["ssl_context"] = client._transport._pool._ssl_context
        finally:
            await client.aclose()
        yield (None, None, lambda: None)

    monkeypatch.setattr(sh_mod, "streamablehttp_client", _fake_streamable)

    with caplog.at_level("DEBUG"):
        async with mcp_utils.streamable_http_client(
            "https://mcp.example.com/mcp", verify=custom_ctx
        ):
            pass

    assert captured["ssl_context"] is custom_ctx
    assert "ignored" not in caplog.text.lower()


@pytest.mark.asyncio
async def test_streamable_http_client_blocks_private_url_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv(mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, raising=False)

    with pytest.raises(ValueError, match="Blocked forbidden MCP server address"):
        async with mcp_utils.streamable_http_client("http://169.254.169.254/mcp"):
            pass


@pytest.mark.asyncio
async def test_pinned_backend_real_https_preserves_sni_host_and_cert(
    monkeypatch: pytest.MonkeyPatch, tmp_path
):
    """Real local TLS test: TCP dials 127.0.0.1 while SNI/Host/cert use mcp.test."""
    now = datetime.datetime.now(datetime.timezone.utc)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "mcp.test")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("mcp.test")]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / "mcp_test.pem"
    key_path = tmp_path / "mcp_test.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )

    seen_hosts: list[str] = []
    seen_sni: list[str | None] = []
    dialed_targets: list[str] = []

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            seen_hosts.append(self.headers.get("Host", ""))
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    server_ctx.sni_callback = lambda sock, server_name, ctx: seen_sni.append(
        server_name
    )

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    server.socket = server_ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    client_ctx = ssl.create_default_context(cafile=str(cert_path))
    orig_connect_tcp = mcp_url_security.AnyIOBackend.connect_tcp

    async def _spy_connect_tcp(
        self, host, port, timeout=None, local_address=None, socket_options=None
    ):
        dialed_targets.append(host)
        return await orig_connect_tcp(
            self,
            host,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )

    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, f"mcp.test:{port}"
    )
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("127.0.0.1"))
    monkeypatch.setattr(mcp_url_security.AnyIOBackend, "connect_tcp", _spy_connect_tcp)

    try:
        transport = mcp_url_security.create_pinned_mcp_transport(verify=client_ctx)
        async with httpx.AsyncClient(
            transport=transport, follow_redirects=False, trust_env=False
        ) as client:
            resp = await client.get(f"https://mcp.test:{port}/health")
            assert resp.status_code == 200
            assert resp.text == "ok"
    finally:
        server.shutdown()
        server.server_close()

    assert dialed_targets == ["127.0.0.1"]
    assert seen_sni == ["mcp.test"]
    assert seen_hosts == [f"mcp.test:{port}"]


@pytest.mark.asyncio
async def test_create_pinned_mcp_transport_honors_ssl_cert_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path
):
    """SSL_CERT_FILE remains honored while proxy env vars stay disabled."""
    now = datetime.datetime.now(datetime.timezone.utc)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "mcp.test")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("mcp.test")]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / "org_ca.pem"
    key_path = tmp_path / "org_ca.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    server.socket = server_ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    monkeypatch.setenv("SSL_CERT_FILE", str(cert_path))
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv(
        mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, f"mcp.test:{port}"
    )
    monkeypatch.setattr(socket, "getaddrinfo", _fake_addrinfo("127.0.0.1"))

    try:
        transport = mcp_url_security.create_pinned_mcp_transport(verify=True)
        async with httpx.AsyncClient(
            transport=transport, follow_redirects=False, trust_env=False
        ) as client:
            resp = await client.get(f"https://mcp.test:{port}/health")
            assert resp.status_code == 200
            assert resp.text == "ok"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.asyncio
async def test_streamable_http_client_real_roundtrip_and_no_redirect(
    monkeypatch: pytest.MonkeyPatch,
):
    seen: list[tuple[str, str]] = []
    secret_hit = False

    class _SecretHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            nonlocal secret_hit
            secret_hit = True
            self.send_response(200)
            self.end_headers()

    class _MCPHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            seen.append((self.path, body.get("method", "")))
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{secret_port}/secret")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if body.get("id") is None:
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            payload = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": body["id"],
                    "result": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "serverInfo": {"name": "test-streamable", "version": "0.1"},
                    },
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    secret_server = ThreadingHTTPServer(("127.0.0.1", 0), _SecretHandler)
    secret_port = secret_server.server_address[1]
    mcp_server = ThreadingHTTPServer(("127.0.0.1", 0), _MCPHandler)
    mcp_port = mcp_server.server_address[1]
    threading.Thread(target=secret_server.serve_forever, daemon=True).start()
    threading.Thread(target=mcp_server.serve_forever, daemon=True).start()

    try:
        monkeypatch.setenv(
            mcp_url_security.MCP_ALLOW_PRIVATE_TARGETS_ENV, f"127.0.0.1:{mcp_port}"
        )
        async with mcp_utils.streamable_http_client(
            f"http://127.0.0.1:{mcp_port}/mcp", timeout=5, sse_read_timeout=5
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                init_result = await session.initialize()
                assert init_result.serverInfo.name == "test-streamable"

        try:
            async with mcp_utils.streamable_http_client(
                f"http://127.0.0.1:{mcp_port}/redirect", timeout=5, sse_read_timeout=5
            ) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
        except Exception as exc:
            pending: list[BaseException] = [exc]
            leaves: list[BaseException] = []
            while pending:
                cur = pending.pop()
                nested = getattr(cur, "exceptions", None)
                if nested:
                    pending.extend(nested)
                else:
                    leaves.append(cur)
            assert any(
                isinstance(sub, httpx.HTTPStatusError)
                and sub.response.status_code == 302
                for sub in leaves
            )
        else:
            raise AssertionError("expected 302 redirect to fail without following")
    finally:
        mcp_server.shutdown()
        mcp_server.server_close()
        secret_server.shutdown()
        secret_server.server_close()

    assert ("/mcp", "initialize") in seen
    assert ("/redirect", "initialize") in seen
    assert secret_hit is False
