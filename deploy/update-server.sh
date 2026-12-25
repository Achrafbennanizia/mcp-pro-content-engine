#!/usr/bin/env sh
# Run on your computer from the repository root: copy the code to the server and rebuild the service.
#   sh deploy/update-server.sh SSH_HOST
# SSH_HOST is an admin login; sudo asks for its password. Tokens and account config on the server stay.
set -eu
host=${1:?usage: sh deploy/update-server.sh SSH_HOST}
COPYFILE_DISABLE=1 tar czf - --exclude __pycache__ Dockerfile .dockerignore .env.example config/accounts.example.json mcp_pro deploy |
  ssh "$host" 'rm -rf "$HOME/.mcp_pro_src" && mkdir "$HOME/.mcp_pro_src" && tar xzf - -C "$HOME/.mcp_pro_src"'
ssh -t "$host" 'cd "$HOME/.mcp_pro_src" && sh deploy/setup-server.sh'
