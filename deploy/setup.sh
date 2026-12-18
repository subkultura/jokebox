#!/bin/bash
# Jokebox kiosk PC post-install setup (Debian 13, minimal + SSH server install).
# Run as root from the repo copy on the target:   sudo bash deploy/setup.sh
# Idempotent: repo bits are symlinked, so a later git pull + rerun refreshes them.
set -euo pipefail

KB_USER="${1:-jokebox}"              # keep in sync with deploy/systemd/getty@tty1.service.d/autologin.conf
KB_HOME="/home/$KB_USER"
KB_REPO_DIR="$(cd "$(dirname "${0}")/.." && pwd)"
SRV="/srv/jokebox"

if [ "$(id -u)" -ne 0 ]; then
    echo "run as root: sudo bash deploy/setup.sh"
    exit 1
fi

# 1. kiosk user + sudo (sudo is not in the minimal netinst set)
if ! id "$KB_USER" >/dev/null 2>&1; then
    useradd -m -s /bin/bash --comment "Jokebox kiosk" "$KB_USER"
fi
apt-get update
apt-get install -y --no-install-recommends sudo
usermod -aG sudo,audio,input,video,docker "$KB_USER" 2>/dev/null || usermod -aG sudo,audio,input,video "$KB_USER"

# 2. desktop/audio/touch/tooling packages. Chromium talks to pipewire through the
#    ALSA and Pulse emulations, so pipewire-alsa + pipewire-pulse ride along.
#    input-utils ships inputattach (serial touch).
apt-get install -y --no-install-recommends \
    xserver-xorg xinit x11-xserver-utils chromium \
    xinput xinput-calibrator \
    pipewire wireplumber pipewire-alsa pipewire-pulse \
    git ffmpeg alsa-utils input-utils openssh-server

# 3. runtime state (music/data/covers/recordings per docker-compose.yml)
install -d -o "$KB_USER" -g "$KB_USER" -m 755 \
    "$SRV" "$SRV/music" "$SRV/data" "$SRV/covers" "$SRV/recordings"

# 4. ssh key for this Mac (only the .pub travels on the USB)
install -d -m 700 -o "$KB_USER" -g "$KB_USER" "$KB_HOME/.ssh"
install -m 600 -o "$KB_USER" -g "$KB_USER" "$KB_REPO_DIR/deploy/authorized_keys" "$KB_HOME/.ssh/authorized_keys"

# 5. kiosk dotfiles + systemd units, symlinked into place
ln -sfn "$KB_REPO_DIR/deploy/xinitrc" "$KB_HOME/.xinitrc"
ln -sfn "$KB_REPO_DIR/deploy/bash_profile" "$KB_HOME/.bash_profile"
chown -h "$KB_USER":"$KB_USER" "$KB_HOME/.xinitrc" "$KB_HOME/.bash_profile"

ln -sfn "$KB_REPO_DIR/deploy/systemd/jokebox-touch.service" /etc/systemd/system/jokebox-touch.service
ln -sfn "$KB_REPO_DIR/deploy/systemd/jokebox-record.service" /etc/systemd/system/jokebox-record.service
ln -sfn "$KB_REPO_DIR/deploy/systemd/getty@tty1.service.d" /etc/systemd/system/getty@tty1.service.d
install -m 644 "$KB_REPO_DIR/deploy/udev/99-jokebox-touch.rules" /etc/udev/rules.d/99-jokebox-touch.rules
udevadm control --reload

# 6. docker with compose plugin (official repo, matches the compose file's needs)
if ! command -v docker >/dev/null 2>&1; then
    apt-get install -y ca-certificates curl gnupg
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
    echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
        > /etc/apt/sources.list.d/docker.list
    apt-get update
    apt-get install -y --no-install-recommends docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
usermod -aG docker "$KB_USER"

# 7. tailscale (installer enables tailscaled; `tailscale up` is the one manual step)
if ! command -v tailscale >/dev/null 2>&1; then
    curl -fsSL https://tailscale.com/install.sh | sh
fi
systemctl enable --now tailscaled

# 8. touch unit: --wait means it idles until /dev/jokebox-touch appears (udev rule)
systemctl daemon-reload
systemctl enable jokebox-touch.service
# jokebox-record.service stays DISABLED until the mixer rec-out chain is wired (step 3 of README)

cat <<EOF

Done. Manual steps left (details in deploy/README.md):
 1. sudo tailscale up            # your account login
 2. 4:3 CRT video mode + touch calibration (deploy/README.md, hardware TODOs)
 3. docker compose up -d --build # from the repo copy, after .env is in place
EOF
