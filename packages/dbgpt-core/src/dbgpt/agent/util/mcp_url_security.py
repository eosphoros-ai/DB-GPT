"""SSRF and DNS-rebinding guards for remote MCP server endpoints."""

import ipaddress
import logging
import os
import socket
import ssl
import threading
from contextlib import nullcontext
from typing import Any
from urllib.parse import urlparse

import anyio
import httpcore
import httpx
from httpcore._backends.anyio import AnyIOBackend

logger = logging.getLogger(__name__)

# Explicit administrator authorization for private/loopback/CGNAT MCP server
# targets. Comma-separated exact ``host:port`` entries (IPv6 as ``[::1]:8162``).
# Empty by default (fail-closed). Prefer IP literals in production: authorizing
# a hostname trusts its DNS resolution for private/loopback/CGNAT targets. Even
# when authorized, link-local (including cloud metadata 169.254.169.254),
# unspecified, multicast, and reserved IPs remain unconditionally blocked.
MCP_ALLOW_PRIVATE_TARGETS_ENV = "DBGPT_MCP_ALLOW_PRIVATE_TARGETS"
_ALLOWED_MCP_SCHEMES = frozenset({"http", "https"})
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")
_DNS_RESOLVE_TIMEOUT_S = 5.0
_DNS_RESOLVE_CONCURRENCY = 16
_DNS_RESOLVE_SEMAPHORE = threading.BoundedSemaphore(_DNS_RESOLVE_CONCURRENCY)
_HAPPY_EYEBALLS_DELAY_S = 0.25


def _normalize_mcp_host(raw_host: str) -> str:
    host = raw_host.strip().lower().rstrip(".")
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if not host or any(ch.isspace() for ch in host):
        raise ValueError("MCP server URL must include a valid host")
    if "%" in host:
        raise ValueError(f"MCP server host must not contain a zone ID: {raw_host!r}")
    if any(ch in host for ch in "/?#@\\"):
        raise ValueError(f"MCP server host contains invalid characters: {raw_host!r}")
    if not host.isascii():
        # Match httpx's IDNA/UTS #46 normalization (e.g. ``faß`` -> ``xn--fa-hia``)
        # so preflight validation and dial-time hostnames always agree.
        url_host = f"[{host}]" if ":" in host else host
        try:
            raw = httpx.URL(f"http://{url_host}").raw_host
            host = raw.decode("ascii").rstrip(".")
        except (httpx.InvalidURL, UnicodeError) as exc:
            raise ValueError(f"Invalid IDN MCP server host: {raw_host!r}") from exc
    try:
        # Canonicalize IPv6/IPv4 literals so expanded and compressed forms match.
        return str(ipaddress.ip_address(host))
    except ValueError:
        return host


def _parse_private_target_entry(raw_item: str) -> tuple[str, int] | None:
    item = raw_item.strip()
    if not item:
        return None
    if "*" in item:
        logger.warning(
            "Ignoring wildcard %s entry %r (expected exact host:port)",
            MCP_ALLOW_PRIVATE_TARGETS_ENV,
            item,
        )
        return None

    if item.startswith("["):
        end_bracket = item.find("]")
        if end_bracket == -1 or item[end_bracket + 1 : end_bracket + 2] != ":":
            logger.warning(
                "Ignoring invalid %s entry %r (expected [ipv6]:port)",
                MCP_ALLOW_PRIVATE_TARGETS_ENV,
                item,
            )
            return None
        host_part = item[1:end_bracket]
        port_part = item[end_bracket + 2 :]
    else:
        if item.count(":") != 1:
            logger.warning(
                "Ignoring invalid %s entry %r (expected exact host:port)",
                MCP_ALLOW_PRIVATE_TARGETS_ENV,
                item,
            )
            return None
        host_part, port_part = item.split(":", 1)

    if not port_part.isdigit():
        logger.warning(
            "Ignoring invalid %s entry %r (expected exact host:port)",
            MCP_ALLOW_PRIVATE_TARGETS_ENV,
            item,
        )
        return None
    try:
        host = _normalize_mcp_host(host_part)
    except ValueError:
        logger.warning(
            "Ignoring invalid %s entry %r (expected exact host:port)",
            MCP_ALLOW_PRIVATE_TARGETS_ENV,
            item,
        )
        return None

    port = int(port_part)
    if not (1 <= port <= 65535):
        logger.warning(
            "Ignoring out-of-range port in %s entry %r",
            MCP_ALLOW_PRIVATE_TARGETS_ENV,
            item,
        )
        return None
    return (host, port)


def _get_allowed_private_targets() -> set[tuple[str, int]]:
    raw = os.environ.get(MCP_ALLOW_PRIVATE_TARGETS_ENV, "")
    allowed: set[tuple[str, int]] = set()
    for item in raw.split(","):
        parsed = _parse_private_target_entry(item)
        if parsed is not None:
            allowed.add(parsed)
    return allowed


def _unwrap_ip(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def _is_always_blocked_ip(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> bool:
    if ip.is_link_local or ip.is_unspecified or ip.is_multicast:
        return True
    # In Python's stdlib ipaddress, IPv6 loopback (::1) is also flagged as
    # is_reserved, while reserved IPv4 addresses like 240.0.0.1 and
    # 255.255.255.255 are flagged as both is_private and is_reserved. Only
    # exclude loopback so reserved addresses stay unconditionally forbidden.
    return ip.is_reserved and not ip.is_loopback


def _is_private_or_loopback_ip(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> bool:
    if ip.is_private or ip.is_loopback:
        return True
    # Deprecated IPv6 site-local (fec0::/10, RFC 3879) is reported as
    # is_private=False and is_global=True in Python's stdlib ipaddress.
    if isinstance(ip, ipaddress.IPv6Address) and ip.is_site_local:
        return True
    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NETWORK:
        return True
    return False


def _resolve_and_validate_mcp_host(host: str, port: int) -> list[str]:
    """Resolve *host* once and validate every resolved IP for ``host:port``.

    Always rejects link-local (including cloud metadata ``169.254.169.254``),
    unspecified, multicast, and reserved addresses — even when the target is
    listed in ``DBGPT_MCP_ALLOW_PRIVATE_TARGETS``. Private, loopback, and CGNAT
    addresses are permitted only for exact ``host:port`` entries authorized via
    that environment variable.

    Returns the deduplicated list of validated IP strings to pin onto the TCP
    connection.
    """
    normalized_host = _normalize_mcp_host(host)
    if not (1 <= port <= 65535):
        raise ValueError(f"Invalid MCP server port: {port}")

    allow_private = (normalized_host, port) in _get_allowed_private_targets()

    # Check literal IPs directly without relying on OS resolver behavior.
    try:
        literal_ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None = (
            ipaddress.ip_address(normalized_host)
        )
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        resolved_ips = [_unwrap_ip(literal_ip)]
    else:
        if not _DNS_RESOLVE_SEMAPHORE.acquire(blocking=False):
            raise ValueError(
                f"DNS resolution concurrency limit reached for MCP host '{host}'"
            )
        try:
            infos = socket.getaddrinfo(normalized_host, None, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ValueError(
                f"DNS resolution failed for MCP server host '{host}': {exc}"
            ) from exc
        finally:
            _DNS_RESOLVE_SEMAPHORE.release()

        if not infos:
            raise ValueError(
                f"DNS resolution returned no addresses for MCP server host '{host}'"
            )

        resolved_ips = [
            _unwrap_ip(ipaddress.ip_address(str(info[4][0]).split("%", 1)[0]))
            for info in infos
        ]

    validated_ips: list[str] = []
    seen: set[str] = set()
    allowed_private_ips: list[str] = []
    for ip in resolved_ips:
        if _is_always_blocked_ip(ip):
            raise ValueError(
                f"Blocked forbidden MCP server address for '{host}:{port}': {ip}"
            )
        if _is_private_or_loopback_ip(ip):
            if not allow_private:
                raise ValueError(
                    f"Blocked non-public MCP server address for '{host}:{port}': {ip}"
                )
            ip_str = str(ip)
            if ip_str not in allowed_private_ips:
                allowed_private_ips.append(ip_str)
        ip_str = str(ip)
        if ip_str not in seen:
            seen.add(ip_str)
            validated_ips.append(ip_str)

    if allowed_private_ips:
        logger.warning(
            "Allowing private/loopback MCP target %s:%d (%s) via %s",
            normalized_host,
            port,
            ", ".join(allowed_private_ips),
            MCP_ALLOW_PRIVATE_TARGETS_ENV,
        )

    return validated_ips


async def _async_resolve_and_validate_mcp_host(
    host: str, port: int, timeout: float | None = None
) -> list[str]:
    """Run DNS resolution/validation off the event loop with a hard timeout."""
    resolve_timeout = (
        _DNS_RESOLVE_TIMEOUT_S
        if timeout is None
        else min(timeout, _DNS_RESOLVE_TIMEOUT_S)
    )
    try:
        with anyio.fail_after(resolve_timeout):
            return await anyio.to_thread.run_sync(
                _resolve_and_validate_mcp_host,
                host,
                port,
                abandon_on_cancel=True,
            )
    except TimeoutError as exc:
        raise TimeoutError(
            f"DNS resolution timed out for MCP server host '{host}'"
        ) from exc


class PinnedPublicNetworkBackend(AnyIOBackend):
    """AnyIO network backend that pins validated IPs onto the TCP connection.

    ``httpcore`` invokes ``connect_tcp`` only for the TCP dial and keeps the
    original hostname for the HTTP ``Host`` header, TLS SNI, and certificate
    verification, eliminating DNS-rebinding TOCTOU without breaking HTTPS.
    """

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ):
        deadline = None if timeout is None else anyio.current_time() + timeout
        resolve_timeout = (
            _DNS_RESOLVE_TIMEOUT_S
            if deadline is None
            else max(deadline - anyio.current_time(), 0.0)
        )
        if deadline is not None and resolve_timeout <= 0.0:
            raise httpcore.ConnectTimeout(
                f"Timed out resolving MCP server host '{host}'"
            )

        try:
            validated_ips = await _async_resolve_and_validate_mcp_host(
                host, port, timeout=resolve_timeout
            )
        except TimeoutError as exc:
            raise httpcore.ConnectTimeout(
                f"Timed out resolving MCP server host '{host}'"
            ) from exc

        # Single validated IP: skip TaskGroup overhead while keeping shared deadline.
        if len(validated_ips) == 1:
            dial_timeout = (
                None if deadline is None else max(deadline - anyio.current_time(), 0.0)
            )
            if deadline is not None and dial_timeout <= 0.0:
                raise httpcore.ConnectTimeout(
                    f"Timed out connecting to MCP server host '{host}:{port}'"
                )
            return await super().connect_tcp(
                validated_ips[0],
                port,
                timeout=dial_timeout,
                local_address=local_address,
                socket_options=socket_options,
            )

        # Happy Eyeballs across validated IPs only, sharing one deadline budget.
        winner: list[Any] = []
        last_exc: list[Exception] = []
        attempt_done = [anyio.Event() for _ in validated_ips]

        async def _dial(
            idx: int, target_ip: str, cancel_scope: anyio.CancelScope
        ) -> None:
            dial_timeout = (
                None if deadline is None else max(deadline - anyio.current_time(), 0.0)
            )
            if deadline is not None and dial_timeout <= 0.0:
                attempt_done[idx].set()
                return
            try:
                stream = await super(PinnedPublicNetworkBackend, self).connect_tcp(
                    target_ip,
                    port,
                    timeout=dial_timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except Exception as exc:  # noqa: BLE001
                last_exc.append(exc)
                return
            finally:
                attempt_done[idx].set()

            if not winner:
                winner.append(stream)
                cancel_scope.cancel()
            else:
                with anyio.CancelScope(shield=True):
                    await stream.aclose()

        deadline_ctx = (
            anyio.CancelScope(deadline=deadline)
            if deadline is not None
            else nullcontext()
        )
        try:
            with deadline_ctx:
                async with anyio.create_task_group() as tg:
                    for idx, target_ip in enumerate(validated_ips):
                        if idx > 0:
                            with anyio.move_on_after(_HAPPY_EYEBALLS_DELAY_S):
                                await attempt_done[idx - 1].wait()
                        if winner:
                            break
                        if deadline is not None and anyio.current_time() >= deadline:
                            break
                        tg.start_soon(_dial, idx, target_ip, tg.cancel_scope)
        except BaseException:
            if winner:
                with anyio.CancelScope(shield=True):
                    await winner[0].aclose()
            raise

        if winner:
            return winner[0]
        if deadline is not None and anyio.current_time() >= deadline:
            raise httpcore.ConnectTimeout(
                f"Timed out connecting to MCP server host '{host}:{port}'"
            )
        if last_exc:
            raise last_exc[-1]
        raise httpcore.ConnectError(
            f"Failed to connect to MCP server host '{host}:{port}'"
        )

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Any = None,
    ):
        raise ValueError("Unix domain sockets are not allowed for MCP connections")


def create_pinned_mcp_transport(
    verify: ssl.SSLContext | str | bool = True,
) -> httpx.AsyncHTTPTransport:
    """Build an ``httpx.AsyncHTTPTransport`` backed by PinnedPublicNetworkBackend."""
    # Allow SSL_CERT_FILE / SSL_CERT_DIR for org-issued CAs; proxy env vars
    # remain disabled via trust_env=False on the transport and client.
    ssl_context = httpx.create_ssl_context(verify=verify, trust_env=True)
    transport = httpx.AsyncHTTPTransport(verify=verify, trust_env=False)
    transport._pool = httpcore.AsyncConnectionPool(
        ssl_context=ssl_context,
        max_connections=100,
        max_keepalive_connections=20,
        keepalive_expiry=5.0,
        network_backend=PinnedPublicNetworkBackend(),
    )
    return transport


def _parse_and_validate_mcp_url(url: str) -> tuple[str, str, int]:
    """Validate MCP URL syntax synchronously without performing DNS lookups."""
    if not isinstance(url, str):
        raise ValueError("MCP server URL must be a string")
    candidate = url.strip()
    if not candidate:
        raise ValueError("MCP server URL must not be empty")

    parsed = urlparse(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_MCP_SCHEMES:
        raise ValueError(f"Unsupported MCP server URL scheme: {parsed.scheme!r}")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("MCP server URL must not include userinfo credentials")

    host = parsed.hostname
    if not host:
        raise ValueError("MCP server URL must include a host")

    try:
        explicit_port = parsed.port
    except ValueError as exc:
        raise ValueError(f"Invalid port in MCP server URL: {exc}") from exc
    port = (
        explicit_port
        if explicit_port is not None
        else (443 if scheme == "https" else 80)
    )
    return candidate, host, port


def validate_mcp_server_url(url: str) -> str:
    """Validate an MCP server endpoint URL against SSRF.

    Enforces ``http``/``https`` schemes, unconditionally rejects link-local
    (including cloud metadata ``169.254.169.254``), unspecified, multicast,
    and reserved addresses (after unwrapping IPv4-mapped IPv6), and rejects
    private/loopback/CGNAT addresses unless the exact ``host:port`` is
    authorized via ``DBGPT_MCP_ALLOW_PRIVATE_TARGETS``.
    """
    candidate, host, port = _parse_and_validate_mcp_url(url)
    _resolve_and_validate_mcp_host(host, port)
    return candidate


async def async_validate_mcp_server_url(url: str, timeout: float | None = None) -> str:
    """Async counterpart to :func:`validate_mcp_server_url` for event loops."""
    candidate, host, port = _parse_and_validate_mcp_url(url)
    await _async_resolve_and_validate_mcp_host(host, port, timeout=timeout)
    return candidate


async def async_validate_mcp_server_urls(
    server_uri: str | list[str], timeout: float | None = None
) -> list[str]:
    """Validate one or more MCP server URLs asynchronously (``;``-delimited)."""
    if isinstance(server_uri, list):
        raw_items = server_uri
    elif isinstance(server_uri, str):
        raw_items = server_uri.split(";")
    else:
        raise ValueError("MCP server_uri must be a string or list of strings")

    validated: list[str] = []
    for item in raw_items:
        validated.append(await async_validate_mcp_server_url(item, timeout=timeout))

    if not validated:
        raise ValueError("MCP server_uri must not be empty")
    return validated
