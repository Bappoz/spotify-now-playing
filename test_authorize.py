import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import requests

import authorize


class AuthorizationTests(unittest.TestCase):
    def test_callback_rejects_unknown_state(self):
        results = []
        def browser(url):
            state = parse_qs(urlsplit(url).query)["state"][0]
            def navigate():
                for value in ("wrong", state):
                    response = requests.get(authorize.REDIRECT, timeout=3,
                                            params={"code": "demo", "state": value})
                    results.append(response.status_code)
            self.worker = threading.Thread(target=navigate)
            self.worker.start()
            return True

        with patch("authorize.webbrowser.open", browser):
            self.assertEqual(authorize.authorize("client"), "demo")
        self.worker.join()
        self.assertEqual(results, [400, 200])

    @patch("authorize.requests.post")
    def test_permissions(self, post):
        post.return_value.status_code = 200
        data = {"refresh_token": "example", "scope": "user-read-currently-playing"}
        post.return_value.json.return_value = data
        with self.assertRaises(SystemExit):
            authorize.exchange("id", "secret", "code")
        data["scope"] = authorize.SCOPES
        self.assertEqual(authorize.exchange("id", "secret", "code"), "example")
