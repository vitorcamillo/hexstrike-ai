"""O servidor escuta em 127.0.0.1 por padrão; HEXSTRIKE_HOST muda o bind."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1] / "hexstrike_server.py"

# Executa o servidor como __main__ com app.run trocado: nada é aberto na rede.
DRIVER = """
import os, runpy, sys
import flask

def fake_run(self, host=None, port=None, **kwargs):
    print(f"BIND={host}:{port}", flush=True)
    os._exit(0)

flask.Flask.run = fake_run
server = sys.argv[1]
sys.argv = [server]
runpy.run_path(server, run_name="__main__")
"""


class BindTest(unittest.TestCase):
    def bind(self, **overrides):
        env = {k: v for k, v in os.environ.items() if not k.startswith("HEXSTRIKE_")}
        env.update(overrides, PYTHONUTF8="1")
        # O servidor cria hexstrike.log no diretório atual.
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, "-c", DRIVER, str(SERVER)],
                cwd=tmp, env=env, capture_output=True, encoding="utf-8", timeout=60,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        return [line for line in result.stdout.splitlines() if line.startswith("BIND=")]

    def test_default_is_loopback(self):
        self.assertEqual(self.bind(), ["BIND=127.0.0.1:8888"])

    def test_host_override(self):
        self.assertEqual(self.bind(HEXSTRIKE_HOST="0.0.0.0"), ["BIND=0.0.0.0:8888"])


if __name__ == "__main__":
    unittest.main()
