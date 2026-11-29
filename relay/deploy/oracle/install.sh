#!/bin/sh
# Run on the Oracle VM (Ubuntu) as root: sudo sh install.sh
# Installs relay.py as a systemd service on port 80 and opens port 80 in the VM firewall.
set -e
cd "$(dirname "$0")"
command -v python3 >/dev/null || { apt-get update && apt-get install -y python3; }
id relay >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin relay
mkdir -p /opt/retrostore-relay
cp ../../relay.py /opt/retrostore-relay/relay.py 2>/dev/null || cp relay.py /opt/retrostore-relay/relay.py
cp retrostore-relay.service /etc/systemd/system/
# Oracle's Ubuntu images block everything but SSH in iptables; allow port 80.
if command -v iptables >/dev/null && ! iptables -C INPUT -p tcp --dport 80 -j ACCEPT 2>/dev/null; then
  iptables -I INPUT 6 -p tcp -m state --state NEW --dport 80 -j ACCEPT
  command -v netfilter-persistent >/dev/null && netfilter-persistent save || true
fi
systemctl daemon-reload
systemctl enable --now retrostore-relay
sleep 2
curl -s -o /dev/null -w 'local check: HTTP %{http_code}\n' http://127.0.0.1/catalog.txt
