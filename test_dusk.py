import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from api import dusk, spotify
from api.exceptions import NoTracksError, AuthenticationError
from api.orchestrator import app


def song(name):
    return {"name": name, "artists": [{"name": "A & B"}],
            "external_urls": {"spotify": "https://open.spotify.com/track/example"}}


class TestDusk(unittest.TestCase):
    def setUp(self):
        dusk._snapshot = None
        self.client = app.test_client()
        for provider, flag in [(dusk.spotify, True), (dusk.lastfm, False)]:
            config = patch.object(provider, "is_configured", return_value=flag)
            config.start()
            self.addCleanup(config.stop)

    def view(self):
        response = self.client.get("/api/orchestrator?theme=dusk")
        self.assertEqual(response.status_code, 200)
        ET.fromstring(response.data)
        return response.get_data(as_text=True)

    @patch.object(spotify, "_api_get")
    def test_live(self, get):
        get.return_value = {"item": song("Rock & <roll>"), "is_playing": True}
        svg = self.view()
        self.assertIn("NOW PLAYING", svg)
        self.assertIn("Rock &amp; &lt;roll&gt;", svg)
        self.assertEqual(get.call_count, 1)
        self.assertEqual(self.client.get("/redirect").location, "https://open.spotify.com/track/example")

    @patch.object(spotify, "_api_get")
    def test_history(self, get):
        for current in (NoTracksError("Spotify"), {"item": song("Paused"), "is_playing": False}):
            dusk._snapshot = None
            get.side_effect = [current, {"items": [{"track": song(x)} for x in ("Alpha", "Beta", "Gamma")]}]
            svg = self.view()
            self.assertIn("RECENTLY PLAYED", svg)
            self.assertLess(svg.index("Alpha"), svg.index("Beta"))
            self.assertIn("Gamma", svg)
            self.assertNotIn("Paused", svg)

    @patch.object(spotify, "_api_get")
    def test_unavailable(self, get):
        get.side_effect = AuthenticationError("Spotify", "sensitive")
        svg = self.view()
        self.assertNotIn("sensitive", svg)
        self.assertIn("Between tracks", svg)
        self.assertIn("open.spotify.com", self.client.get("/redirect").location)

    @patch.object(spotify, "_api_get")
    def test_outage_never_claims_live(self, get):
        get.side_effect = [{"item": song("Wave"), "is_playing": True}, AuthenticationError("Spotify")]
        with patch.object(dusk,"monotonic",side_effect=[2, 80]):
            self.view()
            self.assertIn("LAST SEEN", self.view())

    @patch.object(spotify, "_api_get")
    def test_empty(self, get):
        get.side_effect = [NoTracksError("Spotify"), {"items": []}]
        self.assertIn("Between tracks", self.view())

    @patch("api.dusk.requests.get")
    def test_untrusted_cover(self, get):
        self.assertIsNone(dusk.artwork("https://example.org/cover.jpg"))
        get.assert_not_called()

    @patch("api.dusk.requests.get")
    def test_large_cover(self, get):
        response = get.return_value.__enter__.return_value
        response.status_code = 200
        response.iter_content.return_value = [b"a"*65536]*80
        self.assertIsNone(dusk.artwork("https://i.scdn.co/large"))

    @patch("api.dusk.requests.get")
    def test_temporary_cover_error_is_not_cached(self, get):
        response = get.return_value.__enter__.return_value
        response.status_code = 503
        for _ in range(2):
            with self.assertRaises(OSError):
                dusk.artwork("https://i.scdn.co/retry")
        self.assertEqual(get.call_count, 2)

    @patch("api.dusk.requests.get")
    @patch.object(spotify, "_api_get")
    def test_sound_embeds_album_and_changes_tint(self, get, download):
        from pathlib import Path
        track = song("A < B")
        track["album"] = {"images": [{"url": "https://i.scdn.co/art"}]}
        get.return_value = {"is_playing": True, "item": track}
        response = download.return_value.__enter__.return_value
        response.status_code = 200
        response.iter_content.return_value = [Path("api/templates/phones.webp").read_bytes()]
        data = self.client.get("/api/orchestrator?theme=sound").data
        ET.fromstring(data)
        self.assertIn(b"data:image/jpeg;base64", data)
        self.assertNotIn(b"#69091e", data)
        self.assertIn(b"A &lt; B", data)
        self.assertIn(b'class="wave"', data)


class TestRecent(unittest.TestCase):
    def setUp(self):
        dusk._history = None
        self.client = app.test_client()
        config = patch.object(dusk.spotify, "is_configured", return_value=True)
        config.start()
        self.addCleanup(config.stop)

    @staticmethod
    def play(name, minute=0):
        track = {"name": name, "artists": [{"name": "A"}, {"name": "B"}],
                 "album": {"name": "LP", "images": [{"url": "big"}, {"url": "mid"}, {"url": "small"}]},
                 "external_urls": {"spotify": "https://open.spotify.com/track/" + name}}
        return {"track": track, "played_at": f"2026-12-22T10:{minute:02}:00Z"}

    @patch.object(spotify, "_api_get")
    def test_distinct_plays_newest_first(self, get):
        rows = [self.play(n, 50 - i) for i, n in enumerate(["live", "x", "x", "y", "x", *map(str, range(20))])]
        get.side_effect = [{"is_playing": True, "item": self.play("live")["track"]}, {"items": rows}]
        response = self.client.get("/api/recent")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "*")
        data = response.get_json()
        self.assertEqual(data["playing"]["name"], "live")
        self.assertEqual([t["name"] for t in data["tracks"]], ["x", "y", *map(str, range(8))])
        self.assertEqual(data["tracks"][0], {
            "name": "x", "artist": "A, B", "album": "LP", "cover": "mid",
            "url": "https://open.spotify.com/track/x", "played_at": "2026-12-22T10:49:00Z"})
        self.client.get("/api/recent")
        self.assertEqual(get.call_count, 2)  # second visit came from the cache

    @patch.object(spotify, "_api_get")
    def test_outage_keeps_history_but_not_the_live_track(self, get):
        get.side_effect = [{"is_playing": True, "item": self.play("live")["track"]},
                           {"items": [self.play("x")]}, AuthenticationError("Spotify", "sensitive")]
        with patch.object(dusk, "monotonic", side_effect=[2, 80]):
            self.client.get("/api/recent")
            response = self.client.get("/api/recent")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.get_json()["playing"])
        self.assertEqual(response.get_json()["tracks"][0]["name"], "x")

    @patch.object(spotify, "_api_get")
    def test_never_worked(self, get):
        get.side_effect = AuthenticationError("Spotify", "sensitive")
        response = self.client.get("/api/recent")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json(), {"playing": None, "tracks": []})
        self.assertNotIn(b"sensitive", response.data)

    @patch.object(spotify, "_api_get")
    def test_local_files_without_cover_or_link(self, get):
        get.side_effect = [NoTracksError("Spotify"), {"items": [{"track": {"name": "tape"}}, {"track": None}]}]
        self.assertEqual(self.client.get("/api/recent").get_json()["tracks"], [
            {"name": "tape", "artist": "", "album": "", "url": "", "cover": "", "played_at": None}])
