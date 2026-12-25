#!/usr/bin/env sh
# Run from the repository root on a Linux server with Podman 5+, by an admin with sudo.
# Creates the unprivileged user mcp_pro, which runs this service. Project users: add-project-users.sh.
# Installs no packages. Safe to run again: keeps existing tokens and account config.
set -eu
command -v podman >/dev/null || { echo "install podman first" >&2; exit 1; }
ip=$(tailscale ip -4 | head -n1)

# Lets the users below limit CPU as well as memory.
sudo mkdir -p /etc/systemd/system/user@.service.d
printf '[Service]\nDelegate=cpu cpuset io memory pids\n' | sudo tee /etc/systemd/system/user@.service.d/delegate.conf >/dev/null
sudo systemctl daemon-reload

user=mcp_pro
id "$user" >/dev/null 2>&1 || sudo useradd --create-home --shell /bin/bash "$user"
sudo chmod 700 "/home/$user"
grep -q "^$user:" /etc/subuid || { echo "no subuid range for $user" >&2; exit 1; }
sudo loginctl enable-linger "$user"
sudo systemctl start "user@$(id -u "$user").service"

home=/home/mcp_pro
sudo rm -rf "$home/app"
sudo mkdir -p "$home/app" "$home/.config/containers/systemd"
sudo cp -R Dockerfile .dockerignore mcp_pro "$home/app/"
sudo test -f "$home/accounts.local.json" || sudo cp config/accounts.example.json "$home/accounts.local.json"
if ! sudo test -f "$home/mcp_pro.env"; then
  sudo install -m 600 .env.example "$home/mcp_pro.env"
  # Tokens go through a pipe, so they never show up in the process list.
  for role in AGENT OPERATOR; do
    printf 's/^MCP_PRO_%s_TOKEN=.*/MCP_PRO_%s_TOKEN=%s/\n' "$role" "$role" "$(openssl rand -hex 32)"
  done | sudo sed -i -f - "$home/mcp_pro.env"
fi
sed "s/@PUBLISH_IP@/$ip/" deploy/mcp_pro.container | sudo tee "$home/.config/containers/systemd/mcp_pro.container" >/dev/null
sudo chown -R mcp_pro:mcp_pro "$home/app" "$home/.config" "$home/mcp_pro.env" "$home/accounts.local.json"
sudo chmod 644 "$home/accounts.local.json"

sudo -u mcp_pro -H env XDG_RUNTIME_DIR="/run/user/$(id -u mcp_pro)" sh -c '
  cd && podman build -t localhost/mcp_pro app &&
  systemctl --user daemon-reload && systemctl --user restart mcp_pro &&
  systemctl --user status mcp_pro --no-pager'
echo "Tokens and platform credentials: $home/mcp_pro.env"
echo "Users for other agents: sh deploy/add-project-users.sh KEYDIR"
