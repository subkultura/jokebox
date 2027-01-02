#!/bin/bash
# Jokebox kiosk PC post-install setup (Debian 13, minimal + SSH server install).
# Run from /opt/jokebox as the admin (SSH) user:   sudo bash deploy/setup.sh
# Idempotent: repo bits are symlinked, so a later git pull + rerun refreshes them.
set -euo pipefail

KB_USER="${1:-jokebox}"              # keep in sync with deploy/systemd/getty@tty1.service.d/autologin.conf
KB_HOME="/home/$KB_USER"
KB_ADMIN="${SUDO_USER:-}"             # manages the box over SSH, owns repo + data
KB_REPO_DIR="$(cd "$(dirname "${0}")/.." && pwd)"
SRV="/srv/jokebox"

if [ "$(id -u)" -ne 0 ]; then
    echo "run as root: sudo bash deploy/setup.sh"
    exit 1
fi
if [ -z "$KB_ADMIN" ] || [ "$KB_ADMIN" = root ] || [ "$KB_ADMIN" = "$KB_USER" ]; then
    echo "run with sudo from the admin user, not from root or $KB_USER"
    exit 1
fi

# 1. kiosk user: no password, sudo or docker, it only drives the screen
if ! id "$KB_USER" >/dev/null 2>&1; then
    useradd -m -s /bin/bash --comment "Jokebox kiosk" "$KB_USER"
fi
apt-get update
usermod -aG audio,input,video "$KB_USER"

# 2. desktop/audio/touch/tooling packages. Chromium talks to pipewire through the
#    ALSA and Pulse emulations, so pipewire-alsa + pipewire-pulse ride along.
#    inputattach drives the serial touch.
apt-get install -y --no-install-recommends \
    xserver-xorg xinit x11-xserver-utils chromium \
    xinput xinput-calibrator fonts-noto-color-emoji \
    pipewire wireplumber pipewire-alsa pipewire-pulse \
    git ffmpeg alsa-utils inputattach curl dbus-user-session openssh-server rsync cron

# 3. runtime state (music/data/covers/recordings per docker-compose.yml)
install -d -o "$KB_ADMIN" -g "$KB_ADMIN" -m 755 \
    "$SRV" "$SRV/music" "$SRV/data" "$SRV/covers" "$SRV/recordings"
# the container runs as uid 1000; also fixes files an older root container left behind
chown -R 1000:1000 "$SRV/data" "$SRV/covers"

# 4. kiosk dotfiles + systemd units, symlinked into place
ln -sfn "$KB_REPO_DIR/deploy/xinitrc" "$KB_HOME/.xinitrc"
ln -sfn "$KB_REPO_DIR/deploy/bash_profile" "$KB_HOME/.bash_profile"
chown -h "$KB_USER":"$KB_USER" "$KB_HOME/.xinitrc" "$KB_HOME/.bash_profile"

ln -sfn "$KB_REPO_DIR/deploy/systemd/jokebox-touch.service" /etc/systemd/system/jokebox-touch.service
ln -sfn "$KB_REPO_DIR/deploy/systemd/jokebox-record.service" /etc/systemd/system/jokebox-record.service
ln -sfn "$KB_REPO_DIR/deploy/systemd/getty@tty1.service.d" /etc/systemd/system/getty@tty1.service.d
install -m 644 "$KB_REPO_DIR/deploy/udev/99-jokebox-touch.rules" /etc/udev/rules.d/99-jokebox-touch.rules
udevadm control --reload

# 5. docker with compose plugin (official repo, matches the compose file's needs)
if ! command -v docker >/dev/null 2>&1; then
    apt-get install -y ca-certificates curl gnupg
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
    echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
        > /etc/apt/sources.list.d/docker.list
    apt-get update
    apt-get install -y --no-install-recommends docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi

# 6. tailscale (installer enables tailscaled; `tailscale up` is the one manual step)
if ! command -v tailscale >/dev/null 2>&1; then
    curl -fsSL https://tailscale.com/install.sh | sh
fi
systemctl enable --now tailscaled

# 7. touch unit: retries until /dev/jokebox-touch appears (udev rule)
systemctl daemon-reload
systemctl enable jokebox-touch.service
# jokebox-record.service stays DISABLED until the mixer rec-out chain is wired (step 3 of README)

# 8. music is mounted from jelly (deploy/docker-compose.kiosk.yml). That mount fails while the network is
#    still coming up at boot and docker does not retry it, so the admin's crontab does
if ! grep -q '^COMPOSE_FILE=' "$KB_REPO_DIR/.env" 2>/dev/null; then
    printf '\nCOMPOSE_FILE=docker-compose.yml:deploy/docker-compose.kiosk.yml\n' >> "$KB_REPO_DIR/.env"
fi
usermod -aG docker "$KB_ADMIN"
job="@reboot cd $KB_REPO_DIR && until docker compose up -d --no-build; do sleep 10; done"
{ crontab -u "$KB_ADMIN" -l 2>/dev/null | grep -vF 'docker compose up' || true; echo "$job"; } | crontab -u "$KB_ADMIN" -

cat <<EOF

Done. Manual steps left (details in deploy/README.md):
 1. sudo tailscale up            # your account login
 2. 4:3 CRT video mode + touch calibration (deploy/README.md, hardware TODOs)
 3. sudo docker compose up -d --build # from the repo copy, after .env is in place
EOF
