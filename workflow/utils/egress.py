from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from workflow.settings import load_settings


class EgressBlockedError(ValueError):
    """Raised when a request targets a non-public destination."""


BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".home.arpa",
)


def assert_url_allowed(url: str) -> None:
    """Reject non-HTTP(S) and private/loopback/link-local destinations.

    DNS is resolved here and again by httpx when the connection opens, so a
    determined DNS-rebinding attack remains a residual risk until the connector
    layer pins the resolved address. This guard blocks the common SSRF paths
    (metadata services, loopback, RFC1918, IPv6 ULA/link-local) by default.
    """
    parsed = urlparse(url)

    if parsed.scheme not in {"http", "https"}:
        raise EgressBlockedError(
            f"Request URL must use http or https, got '{parsed.scheme or 'none'}'"
        )

    if parsed.username or parsed.password:
        raise EgressBlockedError("Request URL must not embed credentials")

    host = parsed.hostname

    if not host:
        raise EgressBlockedError("Request URL must include a hostname")

    settings = load_settings()

    if settings.allow_private_egress:
        return

    normalized_host = host.rstrip(".").lower()

    if normalized_host == "localhost" or normalized_host.endswith(BLOCKED_HOST_SUFFIXES):
        raise EgressBlockedError(
            f"Request host '{host}' is a local or internal name"
        )

    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    try:
        addresses = {
            info[4][0]
            for info in socket.getaddrinfo(
                host,
                port,
                type=socket.SOCK_STREAM,
            )
        }
    except (socket.gaierror, UnicodeError) as error:
        raise EgressBlockedError(
            f"Request host '{host}' could not be resolved"
        ) from error

    if not addresses:
        raise EgressBlockedError(
            f"Request host '{host}' could not be resolved"
        )

    for address in addresses:
        _assert_public_address(host, address)


def _assert_public_address(host: str, address: str) -> None:
    # Link-local IPv6 addresses may carry a scope suffix (fe80::1%eth0).
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError as error:
        raise EgressBlockedError(
            f"Request host '{host}' resolved to an invalid address"
        ) from error

    candidates = [ip]

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        candidates.append(ip.ipv4_mapped)

    for candidate in candidates:
        if (
            candidate.is_private
            or candidate.is_loopback
            or candidate.is_link_local
            or candidate.is_multicast
            or candidate.is_reserved
            or candidate.is_unspecified
        ):
            raise EgressBlockedError(
                f"Request host '{host}' resolves to a non-public address"
            )
