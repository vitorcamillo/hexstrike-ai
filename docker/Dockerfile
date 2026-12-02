# HexStrike AI - imagem enxuta web/API defense, isolada (Kali rolling base).
FROM kalilinux/kali-rolling

ENV DEBIAN_FRONTEND=noninteractive
ENV HEXSTRIKE_PORT=8888
# O -p do Docker exige escutar em todas as interfaces do container;
# no host, hexstrike.sh publica só em 127.0.0.1.
ENV HEXSTRIKE_HOST=0.0.0.0

# Toolset curado para pentest DEFENSIVO de apps web/API (não o Kali inteiro).
# NOTA: o container de produção "hexstrike" recebeu ~100 ferramentas extras
# instaladas em runtime (ver imagem hexstrike:pre-upgrade-20261006); este
# Dockerfile cobre a base enxuta + upgrade 2026-10-06 (wordlists/rockyou,
# ProjectDiscovery, Impacket, gitleaks, trufflehog).
# O hexstrike.sh cria o container com --cap-drop ALL (sem SETUID/SETGID/CHOWN/
# DAC_OVERRIDE): `apt install` em runtime tende a falhar; inclua a ferramenta
# aqui e reconstrua a imagem.
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-pip python3-venv python3-dev build-essential libffi-dev \
      nmap nikto sqlmap ffuf gobuster feroxbuster dirb \
      nuclei whatweb wafw00f wfuzz hydra amass \
      sslscan dnsenum dnsrecon john hashcat seclists \
      chromium chromium-driver ca-certificates curl wget git unzip \
      golang-go libpcap-dev gitleaks wordlists \
 && rm -rf /var/lib/apt/lists/*

# Com setcap presente, o postinst do nmap grava cap_net_admin+eip no binário e o
# exec falha com EPERM, pois hexstrike.sh descarta NET_ADMIN. Como root, o nmap
# já recebe NET_RAW do container e não precisa de file capabilities.
RUN if command -v setcap >/dev/null; then \
      getcap /usr/bin/nmap /usr/lib/nmap/nmap 2>/dev/null \
        | awk '/cap_net_admin/ {print $1}' | xargs -r -n1 setcap -r; \
    fi

# Wordlists: garante rockyou descompactado e caminhos usados como default
# pelas tools (dirsearch/api/x8 apontam para arquivos do SecLists).
RUN gunzip -kf /usr/share/wordlists/rockyou.txt.gz \
 && mkdir -p /usr/share/wordlists/api /usr/share/wordlists/dirsearch /usr/share/wordlists/x8 \
 && ln -sf /usr/share/seclists/Discovery/Web-Content/api/api-endpoints.txt /usr/share/wordlists/api/api-endpoints.txt \
 && ln -sf /usr/share/seclists/Discovery/Web-Content/common.txt /usr/share/wordlists/dirsearch/common.txt \
 && ln -sf /usr/share/seclists/Discovery/Web-Content/burp-parameter-names.txt /usr/share/wordlists/x8/params.txt

# ProjectDiscovery (naabu, dnsx, tlsx, alterx, uncover): versões fixas, sem @latest.
RUN export GOBIN=/usr/local/bin && \
    go install github.com/projectdiscovery/naabu/v2/cmd/naabu@v2.3.5 && \
    go install github.com/projectdiscovery/dnsx/cmd/dnsx@v1.2.2 && \
    go install github.com/projectdiscovery/tlsx/cmd/tlsx@v1.2.0 && \
    go install github.com/projectdiscovery/alterx/cmd/alterx@v0.0.6 && \
    go install github.com/projectdiscovery/uncover/cmd/uncover@v1.1.0

# vulnx (sucessor do cvemap; intel de CVE via PDCP). A chave PDCP é
# configurada em runtime com `vulnx auth` — nunca no Dockerfile.
# SHA256 fixo: ao mudar a versão, atualize o hash junto.
RUN mkdir /tmp/vulnx && cd /tmp/vulnx \
 && curl -fsSLO https://github.com/projectdiscovery/vulnx/releases/download/v2.0.2/vulnx_2.0.2_linux_amd64.zip \
 && echo '387abd1c42b0357e1d4257b54528fc38e1d0357b12f05ab12117a4c628a5aaf8  vulnx_2.0.2_linux_amd64.zip' | sha256sum -c - \
 && unzip -o -q vulnx_2.0.2_linux_amd64.zip vulnx -d /usr/local/bin && chmod +x /usr/local/bin/vulnx \
 && rm -r /tmp/vulnx

# dnsx: em rede com UDP 53 externo bloqueado, passe o resolver da LAN
# (mesmo nameserver do /etc/resolv.conf do host) com --build-arg DNSX_RESOLVER=<ip>.
ARG DNSX_RESOLVER=1.1.1.1
RUN mkdir -p /root/.config/dnsx && \
    printf 'resolver: %s\n' "$DNSX_RESOLVER" > /root/.config/dnsx/config.yaml

# TruffleHog (binário oficial da release; SHA256 fixo como acima)
RUN mkdir /tmp/trufflehog && cd /tmp/trufflehog \
 && curl -fsSLO https://github.com/trufflesecurity/trufflehog/releases/download/v3.98.1/trufflehog_3.98.1_linux_amd64.tar.gz \
 && echo 'b65ed23b33e25b3841125e62697d902b7a90d83ee21bdf692d610dc15a631c17  trufflehog_3.98.1_linux_amd64.tar.gz' | sha256sum -c - \
 && tar xzf trufflehog_3.98.1_linux_amd64.tar.gz -C /usr/local/bin trufflehog && chmod +x /usr/local/bin/trufflehog \
 && rm -r /tmp/trufflehog

WORKDIR /app
# venv isolado: evita conflito com os pacotes python do sistema (apt) no Kali/py3.14
RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY docker/requirements-web.txt /app/requirements-web.txt
RUN pip install --no-cache-dir -r /app/requirements-web.txt \
 && pip install --no-cache-dir impacket==0.13.0

COPY hexstrike_server.py hexstrike_mcp.py /app/

EXPOSE 8888
CMD ["python3", "/app/hexstrike_server.py"]
