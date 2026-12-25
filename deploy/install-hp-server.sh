#!/usr/bin/env sh
set -eu
# Run on the Linux server after copying mcp_pro to /opt/mcp_pro
sudo cp deploy/mcp_pro.service /etc/systemd/system/mcp_pro.service
sudo systemctl daemon-reload
sudo systemctl enable --now mcp_pro.service
sudo systemctl status mcp_pro.service --no-pager
