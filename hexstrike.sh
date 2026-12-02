#!/usr/bin/env bash
# Controle do servidor HexStrike isolado em Docker.
# Bind SOMENTE em 127.0.0.1:8888 — nunca exposto na rede (A02/A01).
set -euo pipefail
NAME=hexstrike
IMAGE=hexstrike:web
PORT=8888
NETWORK=hexstrike-net

# Recusa container preexistente publicado fora de 127.0.0.1 (lê a configuração,
# pois `docker port` fica vazio com o container parado).
check_container() {
  local got
  got=$(docker inspect -f '{{.HostConfig.PublishAllPorts}} {{range $p, $b := .HostConfig.PortBindings}}{{range $b}}{{.HostIp}}:{{.HostPort}}->{{$p}} {{end}}{{end}}' "$NAME")
  if [ "$got" != "false 127.0.0.1:${PORT}->${PORT}/tcp " ]; then
    echo "✗ container '$NAME' com portas inesperadas: ${got}" >&2
    echo "  pare-o ('$0 stop') e recrie-o ('$0 rm' descarta o que foi instalado nele; depois '$0 start')" >&2
    exit 1
  fi
  got=$(docker inspect -f '{{.Config.Image}}' "$NAME")
  [ "$got" = "$IMAGE" ] || echo "! container '$NAME' usa a imagem '$got', não '$IMAGE'" >&2
  got=$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$NAME")
  # Em --network host o -p é ignorado e o servidor (0.0.0.0) fica exposto na rede.
  if [ "$got" != "$NETWORK" ]; then
    echo "✗ container '$NAME' está na rede '$got', não em '$NETWORK'; recrie-o ('$0 rm' descarta o que foi instalado nele; depois '$0 start')" >&2
    exit 1
  fi
  # `docker network connect` não muda o NetworkMode: confere também as redes ligadas.
  got=$(docker inspect -f '{{range $n, $c := .NetworkSettings.Networks}}{{$n}} {{end}}' "$NAME")
  if [ "$got" != "$NETWORK " ]; then
    echo "✗ container '$NAME' ligado às redes '$got', esperado só '$NETWORK'; desligue as demais ('docker network disconnect <rede> $NAME') ou recrie-o ('$0 rm' descarta o que foi instalado nele; depois '$0 start')" >&2
    exit 1
  fi
  # O Docker pode gravar as caps com prefixo CAP_ e em outra ordem.
  got=$(docker inspect -f '{{.HostConfig.Privileged}} {{.HostConfig.CapDrop}} {{.HostConfig.CapAdd}} {{.HostConfig.SecurityOpt}}' "$NAME")
  got=${got//CAP_/}
  got=${got//no-new-privileges:true/no-new-privileges}
  case "$got" in
    "false [ALL] [NET_RAW NET_BIND_SERVICE] [no-new-privileges]") ;;
    "false [ALL] [NET_BIND_SERVICE NET_RAW] [no-new-privileges]") ;;
    *)
      echo "✗ container '$NAME' com privilégios inesperados: ${got}; recrie-o ('$0 rm' descarta o que foi instalado nele; depois '$0 start')" >&2
      exit 1 ;;
  esac
}

case "${1:-}" in
  start)
    if docker ps -a --format '{{.Names}}' | grep -qx "$NAME"; then
      check_container
      docker start "$NAME" >/dev/null && echo "✓ container '$NAME' iniciado"
    else
      # Rede dedicada: /api/command não tem autenticação e não pode ficar
      # alcançável por outros containers da bridge padrão.
      docker network inspect "$NETWORK" >/dev/null 2>&1 || docker network create "$NETWORK" >/dev/null
      docker run -d --name "$NAME" --restart unless-stopped \
        --network "$NETWORK" \
        --security-opt no-new-privileges \
        --cap-drop ALL --cap-add NET_RAW --cap-add NET_BIND_SERVICE \
        --memory 4g --pids-limit 1024 \
        -p 127.0.0.1:${PORT}:${PORT} \
        "$IMAGE" >/dev/null && echo "✓ container '$NAME' criado e rodando"
    fi
    ;;
  stop)    docker stop "$NAME" >/dev/null && echo "✓ parado" ;;
  restart) check_container; docker restart "$NAME" >/dev/null && echo "✓ reiniciado" ;;
  rm)      docker rm -f "$NAME" >/dev/null && echo "✓ removido" ;;
  status)
    docker ps -a --filter "name=^${NAME}$" --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
    echo -n "health: "; curl -s --max-time 5 http://127.0.0.1:${PORT}/health | head -c 400 || echo "(sem resposta)"
    echo ;;
  logs)    docker logs --tail "${2:-50}" "$NAME" ;;
  health)  curl -s --max-time 5 http://127.0.0.1:${PORT}/health ;;
  *) echo "uso: $0 {start|stop|restart|rm|status|logs [n]|health}"; exit 1 ;;
esac
