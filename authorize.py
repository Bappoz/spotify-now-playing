"""One-time Spotify authorization from a private terminal on the user's machine."""
import getpass
from http.server import BaseHTTPRequestHandler, HTTPServer
import secrets
import sys
import time
from urllib.parse import parse_qs, urlencode, urlsplit
import webbrowser

import requests

ADDRESS = ("127.0.0.1", 43819)
REDIRECT = "http://127.0.0.1:43819/callback"
SCOPES = "user-read-currently-playing user-read-recently-played"


class Callback(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass  # The request URL contains the authorization code.

    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        if (url.path != "/callback" or query.get("state") != [self.server.state]
                or self.headers.get("Host") != urlsplit(REDIRECT).netloc):
            self.send_error(400, "Unexpected callback")
            return
        self.server.code = query.get("code", [""])[0] if "error" not in query else ""
        self.send_response(200)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Return to the terminal. You can close this tab.")


def authorize(client_id):
    with HTTPServer(ADDRESS, Callback) as server:
        server.state = secrets.token_urlsafe(32)
        server.code = None
        server.timeout = 1
        url = "https://accounts.spotify.com/authorize?" + urlencode({
            "client_id": client_id, "redirect_uri": REDIRECT, "scope": SCOPES,
            "response_type": "code", "state": server.state, "show_dialog": "true"
        })
        if not webbrowser.open(url):
            print("Open this URL on this computer:", url)
        deadline = time.monotonic() + 180
        while server.code is None and time.monotonic() < deadline:
            server.handle_request()
        if not server.code:
            raise SystemExit("Authorization timed out or was declined.")
        return server.code


def exchange(client_id, secret, code):
    try:
        response = requests.post("https://accounts.spotify.com/api/token",
                                 auth=(client_id, secret), timeout=15, allow_redirects=False,
                                 data={"grant_type": "authorization_code", "code": code,
                                       "redirect_uri": REDIRECT})
        if response.status_code != 200:
            raise SystemExit(f"Spotify returned HTTP {response.status_code}. Check app settings.")
        data = response.json()
    except (requests.RequestException, ValueError):
        raise SystemExit("Could not reach Spotify or parse its response.") from None
    if not set(SCOPES.split()) <= set(data.get("scope", "").split()) or not data.get("refresh_token"):
        raise SystemExit("Spotify did not grant both permissions and a refresh token.")
    return data["refresh_token"]


if __name__ == "__main__":
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("Use a private interactive terminal.")
    print("Register this exact redirect URI in your Spotify app first:", REDIRECT)
    client = input("Client ID: ").strip()
    password = getpass.getpass("Client Secret: ").strip()
    if not client or not password:
        raise SystemExit("Both fields are required.")
    token = exchange(client, password, authorize(client))
    print("Copy this value to SPOTIFY_REFRESH_TOKEN on your host. Keep it private.")
    print(token)
