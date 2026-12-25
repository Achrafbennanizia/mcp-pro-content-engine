#!/usr/bin/env sh
# Usage, from the repository root, by an admin with sudo: sh deploy/add-project-users.sh KEYDIR
# Each KEYDIR/<name>.pub becomes a user <name> (no sudo, no password) that can log in with that key.
# Safe to run again; running it with a new .pub file replaces that user's key.
set -eu
keys=${1:?directory with .pub files}

# One shared ceiling for all project users together, so the rest of the server keeps its share.
# Size it to your machine: here 1.5 GB and two CPU threads of a 4 GB, 4 thread server.
printf '[Slice]\nMemoryMax=1536M\nCPUQuota=200%%\nCPUWeight=50\nIOWeight=50\n' |
  sudo tee /etc/systemd/system/projects.slice >/dev/null
for pub in "$keys"/*.pub; do
  user=$(basename "$pub" .pub)
  case $user in *[!a-z0-9_-]*|"") echo "bad user name: $user" >&2; exit 1;; esac
  if id "$user" >/dev/null 2>&1; then
    # Never take over an account that this script did not create.
    getent passwd "$user" | grep -q ":project agent:" || { echo "$user exists and is not a project user" >&2; exit 1; }
  else
    sudo useradd --create-home --shell /bin/bash --comment "project agent" "$user"
  fi
  sudo chmod 700 "/home/$user"
  grep -q "^$user:" /etc/subuid || { echo "no subuid range for $user" >&2; exit 1; }
  # Owned by root, so the agent cannot add keys or lift these restrictions.
  sudo install -d -o root -g root -m 755 "/home/$user/.ssh"
  printf 'restrict,pty,from="100.64.0.0/10,fd7a:115c:a1e0::/48" %s\n' "$(cat "$pub")" |
    sudo tee "/home/$user/.ssh/authorized_keys" >/dev/null
  sudo chmod 644 "/home/$user/.ssh/authorized_keys"
  sudo install -o "$user" -g "$user" -m 644 deploy/HOSTING.md "/home/$user/AGENTS.md"
  sudo loginctl enable-linger "$user"
  uid=$(id -u "$user")
  # The user's services and containers run inside projects.slice; login shells stay in user-$uid.slice.
  sudo mkdir -p "/etc/systemd/system/user@$uid.service.d"
  printf '[Service]\nSlice=projects.slice\nMemoryMax=384M\nCPUQuota=50%%\nTasksMax=300\n' |
    sudo tee "/etc/systemd/system/user@$uid.service.d/projects.conf" >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl set-property "user-$uid.slice" MemoryMax=384M CPUQuota=50% TasksMax=300
  if [ "$(systemctl show "user@$uid.service" -p Slice --value)" != projects.slice ] ||
     ! systemctl show "user@$uid.service" -p ControlGroup --value | grep -q '^/projects.slice/'; then
    sudo systemctl restart "user@$uid.service"
  fi
  echo "ready: $user"
done

# If SSH only admits listed users, list the project users too, from Tailscale addresses only.
# A separate file keeps the existing rules as they are. Without an existing list, adding one
# would lock everybody else out, so nothing is written then.
if sudo sshd -T | grep -q '^allowusers '; then
  conf=/etc/ssh/sshd_config.d/20-project-users.conf
  list=$(getent passwd | awk -F: '$5 == "project agent" {printf " %s@100.64.0.0/10", $1}')
  printf '# Written by add-project-users.sh\nAllowUsers%s\n' "$list" | sudo tee "$conf" >/dev/null
  sudo sshd -t || { sudo rm "$conf"; echo "SSH config check failed; change removed" >&2; exit 1; }
  sudo systemctl reload ssh
  echo "SSH now admits:$list"
fi
