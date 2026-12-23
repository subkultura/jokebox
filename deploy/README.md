# deploy/ — Jokebox kiosk PC (Debian 13)

Target: the jokebox kiosk PC (CRT via DP→VGA, RS-232 touch, Audient audio). The box runs
Debian minimal + SSH, docker compose runs the app (`docker-compose.yml` in the repo root),
Chromium autologins on tty1 and drives the screen. Runtime state lives in `/srv/jokebox/`
(`.env` comes along on the USB stick, never through git).

## Files

| file | goes to (via `setup.sh`) |
|---|---|
| `setup.sh` | run as root on the target; does everything below |
| `xinitrc` | `~kiosk/.xinitrc` (Chromium kiosk on `localhost:8000`) |
| `bash_profile` | `~kiosk/.bash_profile` (`startx` on tty1) |
| `authorized_keys` | `~kiosk/.ssh/authorized_keys` — only the `.pub` ever travels |
| `systemd/jokebox-touch.service` | serial touch: `inputattach --wait -elo /dev/jokebox-touch` |
| `systemd/jokebox-record.service` | ffmpeg FLAC recording from the Audient line-ins (disabled until wired) |
| `systemd/getty@tty1.service.d/autologin.conf` | autologin on tty1 |
| `udev/99-jokebox-touch.rules` | stable `/dev/jokebox-touch` symlink for the RS-232 adapter |

`setup.sh` picks: user (default `jokebox`, in `sudo,audio,input,video,docker`), packages
(xorg, chromium, pipewire+alsa/pulse, input-utils/`inputattach`, ffmpeg, alsa-utils,
docker + compose plugin from docker.com, tailscale via tailscale.com), symlinks the unit
files, and enables `jokebox-touch` (harmless until the adapter shows up).

## USB stick (Samsung, installer + setup bundle)

On the Mac, once the device and erasure are approved. The stick's disk number
moves whenever devices are re-plugged — resolve it fresh, never trust memory
(it was /dev/disk6 on 2026-12-18, /dev/disk9 on 2026-12-23):

```sh
# 1. installer — this erases the stick, write to the WHOLE-DISK node (/dev/rdisk*)
diskutil list external | grep -B5 'Samsung USB'   # ONLY proceed if this shows the stick, e.g. disk9
DSK=disk9            # set to what the grep actually showed
diskutil unmountDisk /dev/$DSK
sudo dd if=~/Downloads/debian-13.8.0-amd64-netinst.iso of=/dev/r${DSK} bs=2m conv=sync

# 2. data partition in the leftover space (ISO checksum already verified vs cdimage)
sudo gpt -r show /dev/$DSK           # confirm layout; if "no GPT", use the fallback below
sudo gpt add -t 12 /dev/$DSK         # new FAT32 partition
diskutil list $DSK                   # find the new slice, e.g. disk9s3
sudo newfs_msdos -v JOKEBOX /dev/r${DSK}s3
diskutil mount /dev/${DSK}s3
rsync -a ~/Downloads/jokebox-usb-bundle/ "/Volumes/JOKEBOX/"
diskutil eject /dev/$DSK

# fallback if the ISO carries no GPT (MBR isohybrid): skip steps 1–2 data partition,
# install Debian from the USB, then copy the bundle from the Mac over LAN scp while
# sshd is up (installer user + password):  scp -r ~/Downloads/jokebox-usb-bundle user@<ip>:
```

Staging source on the Mac: `~/Downloads/jokebox-usb-bundle/jokebox/` = `git archive` of the
deploy branch + `deploy/authorized_keys` + `.env` (runtime admin password — USB only).

## First boot on the target

```sh
# log in as the install user, stick in, then:
sudo bash /media/.../jokebox/deploy/setup.sh          # creates kiosk user & units
# then as kiosk user, repo copy at ~/jokebox with .env in place:
cd ~/jokebox && docker compose up -d --build
sudo tailscale up                                     # the one manual login step
```

Reboot → autologin → X → Chromium → app at `localhost:8000`.

## Hardware TODOs (need the real CRT + adapter)

1. 4:3 @ 75–85 Hz modeline on the CRT → `deploy/xinitrc` (xrandr block at the top).
2. RS-232→USB adapter ids → `deploy/udev/99-jokebox-touch.rules`; inputattach type
   (`-elo`/`-mtouch`) → `deploy/systemd/jokebox-touch.service`; then `xinput_calibrator`
   output → `/etc/X11/xorg.conf.d/99-calibration.conf`.
3. Recording chain: `arecord -L` → `AUDIENT_IN` in `jokebox-record.service`, then
   `sudo systemctl enable --now jokebox-record`. Watch `/srv/jokebox/recordings` disk usage.
4. Chromium audio: confirm `pw-top` shows chromium via pipewire → Audient outs 1/2.
