"""SSRF protection for user-supplied stream URLs.

Letting a visitor make the server open ``rtsp://10.0.0.5`` or
``http://169.254.169.254/`` would expose internal services and cloud
metadata. Only rtsp/http/https are accepted, and by default every resolved
address must be public.
"""

import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

from tracker.web.errors import ApiError

ALLOWED_SCHEMES = frozenset({"rtsp", "http", "https"})
_DEFAULT_PORTS = {"rtsp": 554, "http": 80, "https": 443}


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_global and not ip.is_multicast


async def check_stream_url(url: str, *, allow_private: bool) -> None:
    """Raise ``ApiError`` (422) unless ``url`` is an acceptable stream address.

    Note: a hostile DNS server could still answer differently when OpenCV
    connects (DNS rebinding); run the API without access to sensitive
    internal networks if streams from untrusted users are enabled.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.hostname:
        raise ApiError(
            422,
            "invalid_stream_url",
            "Stream address must start with rtsp://, http:// or https://.",
        )
    if allow_private:
        return
    try:
        port = parsed.port or _DEFAULT_PORTS[parsed.scheme]
        infos = await asyncio.get_running_loop().getaddrinfo(
            parsed.hostname, port, type=socket.SOCK_STREAM
        )
    except OSError, ValueError:
        raise ApiError(422, "stream_unreachable", "We couldn't find that stream address.") from None
    addresses = {str(info[4][0]) for info in infos}
    if not addresses or not all(_is_public(address) for address in addresses):
        raise ApiError(
            422,
            "stream_not_allowed",
            "That stream address points to a private network, which is not allowed.",
        )
