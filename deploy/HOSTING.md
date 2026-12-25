# Hosting on this server: rules for agents

You are on a shared machine with other services. Everything you run goes in a container.

## Where you work
- Log in as your own project user. It has no sudo and uses rootless Podman.
- One folder per project: `~/apps/<name>/`, with its `Dockerfile`. Keep data in volumes named `<name>-...`.
- Your user is capped at 384 MB of memory, half a CPU and 300 processes, and all project users
  together at 1.5 GB. Stay small. Run long-lived services as units (below), not from your shell.

## Do not
- Do not run services directly on the host (no `pip install`, `npm start`, `nohup`, cron or hand-written units).
- Do not ask for sudo or another user's files, and do not log in as anyone else.
- Do not use `--privileged`, `--network=host`, `--pid=host`, added capabilities or a mounted Podman socket.
- Do not publish on `0.0.0.0` and do not expose anything to the public internet.
- Do not stop, change or delete containers, volumes or folders that are not your project's.
  Other users' projects are not yours: do not look for or connect to their services.
- Do not put secrets in images or git. Use an env file with mode 600.

## Run a service
Save as `~/.config/containers/systemd/<name>.container`:

```ini
[Container]
Image=localhost/<name>
ContainerName=<name>
# 127.0.0.1 or the server's Tailscale address, with a free port above 1024
PublishPort=127.0.0.1:18100:8000
ReadOnly=true
DropCapability=all
NoNewPrivileges=true
PodmanArgs=--memory=256m --cpus=0.5 --pids-limit=100

[Service]
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
ss -tln                                   # is the port free?
podman build -t localhost/<name> ~/apps/<name>
systemctl --user daemon-reload
systemctl --user start <name>
journalctl --user -u <name> -n 50
systemctl --user stop <name>              # your project only
```

For a one-off job: `podman run --rm --memory=256m --cpus=0.5 --pids-limit=100 --cap-drop=all <image>`.
Tell the owner what you started, on which port, and how to remove it.
