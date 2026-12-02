"""hexstrike.sh não expõe na rede o /api/command (sem autenticação).

Usa um `docker` falso no PATH; nenhum container real é tocado.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "hexstrike.sh"

# Renderiza só os templates Go que o hexstrike.sh usa; qualquer outro falha.
FAKE_DOCKER = r'''
import json, os, re, sys

base = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
with open(os.path.join(base, "calls.log"), "a") as log:
    log.write(json.dumps(args) + "\n")
with open(os.path.join(base, "state.json")) as f:
    state = json.load(f)
container = state["container"]

PORTS = ("{{range $p, $b := .HostConfig.PortBindings}}{{range $b}}"
         "{{.HostIp}}:{{.HostPort}}->{{$p}} {{end}}{{end}}")
NETWORKS = "{{range $n, $c := .NetworkSettings.Networks}}{{$n}} {{end}}"


def value(match):
    item = container
    for key in match.group(1).split("."):
        item = item[key]
    if isinstance(item, bool):
        return str(item).lower()
    if isinstance(item, list):
        return "[" + " ".join(item) + "]"
    return item


if args[0] == "inspect":
    assert args[1] == "-f" and args[3] == "hexstrike" and container, args
    out = args[2]
    ports = container["HostConfig"]["PortBindings"]
    out = out.replace(PORTS, "".join(
        f"{b['HostIp']}:{b['HostPort']}->{p} " for p in sorted(ports) for b in ports[p]))
    out = out.replace(NETWORKS, "".join(
        f"{n} " for n in sorted(container["NetworkSettings"]["Networks"])))
    out = re.sub(r"\{\{\.([\w.]+)\}\}", value, out)
    assert "{{" not in out, out
    print(out)
elif args[0] == "ps":
    if container:
        print("hexstrike")
elif args[:2] == ["network", "inspect"]:
    sys.exit(0 if state["network"] else 1)
'''

GOOD = {
    "Config": {"Image": "hexstrike:web"},
    "HostConfig": {
        "PublishAllPorts": False,
        "PortBindings": {"8888/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8888"}]},
        "NetworkMode": "hexstrike-net",
        "Privileged": False,
        "CapDrop": ["ALL"],
        "CapAdd": ["NET_RAW", "NET_BIND_SERVICE"],
        "SecurityOpt": ["no-new-privileges"],
    },
    "NetworkSettings": {"Networks": {"hexstrike-net": {}}},
}

RUN_ARGS = [
    "run", "-d", "--name", "hexstrike", "--restart", "unless-stopped",
    "--network", "hexstrike-net",
    "--security-opt", "no-new-privileges",
    "--cap-drop", "ALL", "--cap-add", "NET_RAW", "--cap-add", "NET_BIND_SERVICE",
    "--memory", "4g", "--pids-limit", "1024",
    "-p", "127.0.0.1:8888:8888",
    "hexstrike:web",
]


def binding(ip, port="8888"):
    return {"HostIp": ip, "HostPort": port}


def container(networks=None, **host_config):
    result = copy.deepcopy(GOOD)
    result["HostConfig"].update(host_config)
    if networks is not None:
        result["NetworkSettings"]["Networks"] = {name: {} for name in networks}
    return result


REFUSED = {
    "0.0.0.0": container(PortBindings={"8888/tcp": [binding("0.0.0.0")]}),
    "HostIp vazio": container(PortBindings={"8888/tcp": [binding("")]}),
    "IPv6 aberto": container(PortBindings={"8888/tcp": [binding("127.0.0.1"), binding("::")]}),
    "porta extra": container(PortBindings={
        "8888/tcp": [binding("127.0.0.1")], "9999/tcp": [binding("0.0.0.0", "9999")]}),
    "sem porta": container(PortBindings={}),
    "PublishAllPorts": container(PublishAllPorts=True),
    "rede host": container(networks=["host"], NetworkMode="host"),
    "só NetworkMode host": container(NetworkMode="host"),
    "bridge padrão": container(networks=["bridge"], NetworkMode="bridge"),
    "segunda rede": container(networks=["hexstrike-net", "outra"]),
    "sem rede": container(networks=[]),
    "privileged": container(Privileged=True),
    "cap extra": container(CapAdd=["NET_RAW", "NET_BIND_SERVICE", "SYS_ADMIN"]),
    "cap extra com prefixo": container(
        CapAdd=["CAP_NET_ADMIN", "CAP_NET_BIND_SERVICE", "CAP_NET_RAW"]),
    "sem cap-drop": container(CapDrop=[]),
    "sem no-new-privileges": container(SecurityOpt=[]),
    "no-new-privileges desligado": container(SecurityOpt=["no-new-privileges:false"]),
    "seccomp desligado": container(SecurityOpt=["no-new-privileges", "seccomp=unconfined"]),
}

ACCEPTED = {
    "padrão": container(),
    "caps com prefixo e outra ordem": container(
        CapAdd=["CAP_NET_BIND_SERVICE", "CAP_NET_RAW"], SecurityOpt=["no-new-privileges:true"]),
}


class HexstrikeShTest(unittest.TestCase):
    def run_script(self, command, existing, network=True):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "state.json").write_text(
                json.dumps({"container": existing, "network": network}))
            (base / "fake_docker.py").write_text(FAKE_DOCKER, encoding="utf-8")
            docker = base / "docker"
            docker.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{base}/fake_docker.py" "$@"\n')
            docker.chmod(0o755)
            env = dict(os.environ, PATH=f"{tmp}{os.pathsep}{os.environ['PATH']}")
            result = subprocess.run(
                ["bash", str(SCRIPT), command],
                env=env, capture_output=True, encoding="utf-8", timeout=30,
            )
            log = base / "calls.log"
            calls = [json.loads(line) for line in log.read_text().splitlines()]
        # Falha do docker falso (template desconhecido) não pode passar por recusa.
        self.assertNotIn("Traceback", result.stderr)
        # Só as chamadas que mudam estado.
        changes = [c for c in calls if c[0] not in ("ps", "inspect") and c[:2] != ["network", "inspect"]]
        return result, changes

    def test_new_container_is_isolated(self):
        result, changes = self.run_script("start", None)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(changes, [RUN_ARGS])

    def test_new_container_creates_missing_network(self):
        result, changes = self.run_script("start", None, network=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(changes, [["network", "create", "hexstrike-net"], RUN_ARGS])

    def test_expected_container_is_accepted(self):
        for command in ("start", "restart"):
            for name, existing in ACCEPTED.items():
                with self.subTest(command=command, container=name):
                    result, changes = self.run_script(command, existing)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(changes, [[command, "hexstrike"]])

    def test_unsafe_container_is_refused(self):
        for command in ("start", "restart"):
            for name, existing in REFUSED.items():
                with self.subTest(command=command, container=name):
                    result, changes = self.run_script(command, existing)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn("✗", result.stderr)
                    self.assertEqual(changes, [])


if __name__ == "__main__":
    unittest.main()
