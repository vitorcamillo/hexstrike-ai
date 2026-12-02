"""O /health detecta as ferramentas novas.

Rodar na raiz, com as dependências de docker/requirements-web.txt:
    python3 -m unittest discover -s tests
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# O servidor cria hexstrike.log no diretório atual ao ser importado.
_cwd = os.getcwd()
os.chdir(tempfile.gettempdir())
try:
    import hexstrike_server
finally:
    os.chdir(_cwd)

NEW_TOOLS = [
    "naabu", "dnsx", "tlsx", "alterx", "uncover", "vulnx", "gitleaks", "trufflehog",
    "secretsdump.py", "GetUserSPNs.py", "wmiexec.py", "atexec.py",
]


class HealthToolDetectionTest(unittest.TestCase):
    def tools_status(self, installed):
        def fake_execute(command, use_cache=True):
            return {"success": command in {f"which {tool}" for tool in installed}}

        with patch.object(hexstrike_server, "execute_command", side_effect=fake_execute):
            response = hexstrike_server.app.test_client().get("/health")
        self.assertEqual(response.status_code, 200)
        return response.get_json()["tools_status"]

    def test_new_tools_reported_when_installed(self):
        status = self.tools_status(NEW_TOOLS)
        for tool in NEW_TOOLS:
            with self.subTest(tool=tool):
                self.assertIs(status.get(tool), True)

    def test_new_tools_reported_missing_when_not_installed(self):
        status = self.tools_status([])
        for tool in NEW_TOOLS:
            with self.subTest(tool=tool):
                self.assertIs(status.get(tool), False)


if __name__ == "__main__":
    unittest.main()
