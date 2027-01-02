# deploy/ — Jokebox kiosk PC (Debian 13)

Target: the jokebox kiosk PC (CRT via DP→VGA, RS-232 touch, Audient audio). The box runs
Debian minimal + SSH, docker compose runs the app (`docker-compose.yml` in the repo root),
Chromium autologins on tty1 and drives the screen. Runtime state lives in `/srv/jokebox/`
(`.env` comes along on the USB stick, never through git).

## Files

| file | goes to (via `setup.sh`) |
|---|---|
| `setup.sh` | run as root on the target; does everything below |
| `docker-compose.kiosk.yml` | not copied: `.env` adds it to compose, mounting jelly's music |
| `deploy.sh` | run from a checkout: pushes `main` to jelly and the kiosk PC, rebuilds both |
| `sync.sh` | run once: copies jelly's music, DB and covers to the kiosk PC |
| `xinitrc` | `~kiosk/.xinitrc` (Chromium kiosk on `localhost:8000`) |
| `bash_profile` | `~kiosk/.bash_profile` (`startx` on tty1) |
| `systemd/jokebox-touch.service` | serial touch: `inputattach -elo /dev/jokebox-touch` |
| `systemd/jokebox-record.service` | ffmpeg FLAC recording from the Audient line-ins (disabled until wired) |
| `systemd/getty@tty1.service.d/autologin.conf` | autologin on tty1 |
| `udev/99-jokebox-touch.rules` | stable `/dev/jokebox-touch` symlink for the RS-232 adapter |

Two users: the admin (`kostmonautas`: SSH key, sudo, owns `/opt/jokebox` and `/srv/jokebox`)
and the kiosk (`jokebox`: tty1 autologin only, no password, sudo, docker or SSH key).

`setup.sh` creates the kiosk user (default `jokebox`, in `audio,input,video`), installs packages
(xorg, chromium, pipewire+alsa/pulse, `inputattach`, ffmpeg, alsa-utils,
docker + compose plugin from docker.com, tailscale via tailscale.com), symlinks the unit
files, and enables `jokebox-touch` (harmless until the adapter shows up).

## USB stick (Samsung, installer + setup bundle)

`~/Downloads/jokebox-usb.img` is the Debian netinst ISO plus a FAT32 partition `JOKEBOX`
(third MBR entry) holding `jokebox.tar.gz` (this repo + `.env`, runtime admin password — USB
only) and this README. A tarball because FAT drops the exec bits. Writing it erases the stick:

```sh
D=$(diskutil info "/Volumes/Samsung USB" | awk '/Part of Whole/{print $4}')
diskutil list $D                     # ONLY proceed if this shows the 128 GB Samsung stick
diskutil unmountDisk $D
sudo dd if=~/Downloads/jokebox-usb.img of=/dev/r$D bs=4m
diskutil eject $D
```

## Install on the target

Needs wired internet (netinst). Boot the stick and in the Debian installer: leave the root
password empty (gives the user sudo), create the admin user `kostmonautas`, guided partitioning
on the internal disk, and select only "SSH server" and "standard system utilities".

Log in as `kostmonautas` on the new system, stick in, then:

```sh
sudo install -d -o $USER -g $USER /opt/jokebox /home/jokebox-data
sudo ln -s /home/jokebox-data /srv/jokebox   # only with a separate /home: music needs the space
sudo mount LABEL=JOKEBOX /mnt
tar xzf /mnt/jokebox.tar.gz -C /opt  # /opt, not /home: systemd reads the unit symlinks at boot
sudo umount /mnt
cd /opt/jokebox
nano .env                            # set ADMIN_PASSWORD
sudo bash deploy/setup.sh
sudo docker compose up -d --build
sudo tailscale up                    # the one manual login step
```

Music is mounted from jelly (see Deploy and sync). Reboot → autologin → X → Chromium → app at
`localhost:8000`.

## Deploy and sync

The kiosk PC is `kostmonautas@kostmos-jokebox` on the tailnet; jelly (`~/jokebox`) still runs too.

```sh
bash deploy/deploy.sh   # main to both hosts
bash deploy/sync.sh     # once: jelly's library to the kiosk PC
```

jelly predates the `/srv/jokebox` bind mounts: before its first deploy, point its `.env` at the
existing volumes, or `deploy.sh` refuses:

```sh
DATA_PATH=/var/lib/docker/volumes/jokebox_data/_data
COVERS_PATH=/var/lib/docker/volumes/jokebox_covers/_data
```

`sync.sh` needs jelly's SSH key on the kiosk PC. It copies the music only if the whole library
fits under `/srv/jokebox/music` (it does not on the 512 GB disk: DB and covers only). Changed units or udev rules still need `sudo bash deploy/setup.sh` there.

The library does not fit the 512 GB disk, so the kiosk mounts jelly's `Music` share read-only over
the LAN (`docker-compose.kiosk.yml`, turned on by `COMPOSE_FILE` in its `.env`). Local music needs
jelly on, and the app starts only once jelly is reachable: a `@reboot` cron job keeps trying.
`setup.sh` adds both. Reserve jelly's address on the router, or update the compose file if it changes.

## Hardware TODOs (need the real CRT + adapter)

1. 4:3 @ 75–85 Hz modeline on the CRT → `deploy/xinitrc` (xrandr block at the top).
2. RS-232→USB adapter ids → `deploy/udev/99-jokebox-touch.rules`; inputattach type
   (`-elo`/`-mtouch`) → `deploy/systemd/jokebox-touch.service`; then `xinput_calibrator`
   output → `/etc/X11/xorg.conf.d/99-calibration.conf`.
3. Recording chain: `arecord -L` → `AUDIENT_IN` in `jokebox-record.service`, then
   `sudo systemctl enable --now jokebox-record`. Watch `/srv/jokebox/recordings` disk usage.
4. Chromium audio: confirm `pw-top` shows chromium via pipewire → Audient outs 1/2.
