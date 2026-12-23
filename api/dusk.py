"""GitHub-safe record player. No remote SVG dependencies or client JavaScript."""
from base64 import b64encode
from pathlib import Path
import colorsys
import math
from functools import lru_cache
from io import BytesIO
import re
from time import monotonic
from threading import Lock
from urllib.parse import urlsplit

import requests
from flask import Response, current_app, render_template
from PIL import Image

from . import lastfm, spotify
from .exceptions import MusicWidgetError

_snapshot = None
_lock = Lock()


def queue():
    with _lock:
        return _refresh()


def _refresh():
    global _snapshot
    now = monotonic()
    if _snapshot and now - _snapshot[0] < 15:
        return _snapshot[1:]
    for service in (spotify, lastfm):
        if not service.is_configured():
            continue
        try:
            tracks = (spotify.listening_queue() if service is spotify
                      else [lastfm.get_now_playing()])
            if tracks:
                state = "Now playing" if tracks[0]["is_playing"] else "Recently played"
                _snapshot = (now, state, tracks)
                return state, tracks
        except (MusicWidgetError, KeyError, TypeError, ValueError, AttributeError) as error:
            # Provider error strings may include user data or request parameters.
            current_app.logger.warning("Music unavailable (%s)", type(error).__name__)
    if _snapshot and now - _snapshot[0] < 3600:
        return "Last seen", _snapshot[2]
    return "Listening room", []


_history = None
_history_lock = Lock()


def history():
    """Latest plays for the /api/recent feed, refreshed at most once a minute."""
    global _history
    with _history_lock:
        now = monotonic()
        if _history and now - _history[0] < 60:
            return _history[1]
        try:
            if spotify.is_configured():
                _history = (now, spotify.listening_history())
                return _history[1]
        except (MusicWidgetError, KeyError, TypeError, ValueError, AttributeError) as error:
            current_app.logger.warning("History unavailable (%s)", type(error).__name__)
        # Older plays are still true during an outage; a live track may not be.
        return {**_history[1], "playing": None} if _history else None


@lru_cache(maxsize=12)
def artwork(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in {
        "i.scdn.co", "lastfm.freetls.fastly.net", "e-cdns-images.dzcdn.net"
    }:
        return None
    buffer = BytesIO()
    with requests.get(url, timeout=3, allow_redirects=False, stream=True) as response:
        if response.status_code != 200:
            raise OSError("Album cover unavailable")
        for chunk in response.iter_content(65536):
            if buffer.tell() + len(chunk) > 5_000_000:
                return None
            buffer.write(chunk)
    with Image.open(buffer) as image:
        if image.width * image.height > 8_000_000:
            return None
        image.thumbnail((280, 280))
        out = BytesIO()
        image.convert("RGB").save(out, "JPEG", quality=86)
    # An album-derived hue with bounded brightness keeps white labels readable.
        sample = image.convert("RGB").resize((12, 12))
        hsv = [colorsys.rgb_to_hsv(*(c/255 for c in rgb)) for rgb in sample.getdata()]
        hue, saturation, _ = max(hsv, key=lambda h: h[1]*h[2])
        tone = colorsys.hsv_to_rgb(hue, min(.82, saturation), .36)
        return b64encode(out.getvalue()).decode("ascii"), "#%02x%02x%02x" % tuple(round(c*255) for c in tone)


_phones = b64encode((Path(__file__).parent / "templates/phones.webp").read_bytes()).decode("ascii")
_wave = [5 + round(31 * abs(math.sin(i*.19)*math.cos(i*.77)) + 6*abs(math.cos(i*1.38))) for i in range(73)]


def widget(theme="dusk"):
    state, tracks = queue()
    cover, tone = None, "#69091e"
    if tracks and tracks[0].get("album_art_url"):
        try:
            cover, tone = artwork(tracks[0]["album_art_url"]) or (cover, tone)
        except (requests.RequestException, OSError, ValueError, Image.DecompressionBombError):
            pass
    # Explicit XML escaping in template, strip invalid XML 1.0 controls first.
    rows = [{key: re.sub(r"[\x00-\x1f\ud800-\udfff\ufffe\uffff]", "", str(row.get(key) or ""))
             for key in ("track_name", "artist_name")} for row in tracks[:3]]
    svg = render_template("sound.svg" if theme == "sound" else "dusk.svg", state=state, rows=rows, cover=cover,
                          tone=tone, wave=_wave, phones=_phones,
                          live=state == "Now playing")
    return Response(svg, mimetype="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=15, s-maxage=30"})
