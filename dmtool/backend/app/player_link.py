"""The address of the player pages for the players' tablets, with a QR code to scan.

The DM's own browser may call the Kampagnenbuch as localhost (always in the native app); tablets need the
computer's address in the local network instead. That one is looked up here, the QR code is drawn as SVG.
"""
import html
import socket

import segno

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]", "0.0.0.0"}


def lan_addresses() -> list[str]:
    """IPv4 addresses of this computer in the local network, the one of the default route first."""
    found: list[str] = []
    # Connecting a UDP socket sends nothing; it only picks the interface that would be used.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    out = []
    for ip in found:
        if ip.startswith(("127.", "169.254.", "0.")) or ip in out:
            continue
        out.append(ip)
    return out


def player_urls(host: str, port: int, path: str) -> list[str]:
    """Where the tablets reach the player pages: the address the DM uses, unless that is this computer
    itself (localhost); then its addresses in the local network."""
    hosts = lan_addresses() if host.lower() in LOCAL_HOSTS else [host]
    return [f"http://{h}:{port}{path}" for h in hosts]


def qr_handout_html(url: str) -> str:
    """The QR code with its address below, as a beamer handout (player_static styles .qr-handout)."""
    return f'<div class="qr-handout">{qr_svg(url)}<div class="qr-handout-url">{html.escape(url)}</div></div>'


def qr_svg(text: str) -> str:
    """A QR code as inline SVG, dark on white with a quiet zone, scaled by its viewBox."""
    qr = segno.make(text, error="m", micro=False)
    return qr.svg_inline(scale=1, border=2, dark="#000", light="#fff", omitsize=True)
