"""Regression tests for the visual tool output endpoint."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# The server creates hexstrike.log in the current working directory on import.
_cwd = os.getcwd()
os.chdir(tempfile.gettempdir())
try:
    import hexstrike_server
finally:
    os.chdir(_cwd)


class VisualToolOutputTest(unittest.TestCase):
    def setUp(self):
        self.client = hexstrike_server.app.test_client()

    def test_formats_tool_output(self):
        response = self.client.post(
            "/api/visual/tool-output",
            json={"tool": "demo", "output": "ok"},
        )

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertIn("DEMO OUTPUT", body["formatted_output"])
        self.assertIn("ok", body["formatted_output"])

    def test_malformed_json_returns_short_bad_request(self):
        response = self.client.post(
            "/api/visual/tool-output",
            data='{"tool":"demo",',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"error": "Invalid JSON"})


if __name__ == "__main__":
    unittest.main()
