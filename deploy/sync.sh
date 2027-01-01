#!/bin/bash
# One-time copy of jelly's library (DB, covers, music) to the kiosk PC. Safe to rerun.
# Run on a machine with SSH access to both; jelly needs its key on the kiosk PC for the music rsync.
set -euo pipefail

SRC=jelly
SRC_MUSIC=/mnt/2data/Music
DST=kostmonautas@kostmos-jokebox
CTR=jokebox-jokebox-1

# -t so sudo can ask for a password where the SSH user is not in the docker group
compose() {
    ssh -t "$DST" "cd /opt/jokebox && if docker info >/dev/null 2>&1; then docker compose $1; else sudo docker compose $1; fi"
}

# 1. music, straight from host to host (rerun resumes), only if it fits on the kiosk disk
need=$(ssh "$SRC" "du -sk $SRC_MUSIC | cut -f1")
have=$(ssh "$DST" "du -skL /srv/jokebox/music | cut -f1")
free=$(ssh "$DST" "df -Pk /srv/jokebox/music/ | awk 'NR==2 {print \$4}'")
# remote output must be a plain number before arithmetic, which would run code hidden in it
for v in "$need" "$have" "$free"; do
    [[ $v =~ ^[0-9]+$ ]] || { echo "unexpected size from a host: $v"; exit 1; }
done
if [ "$need" -le "$((have + free))" ]; then
    # by IP: jelly does not resolve tailnet names
    ip=$(ssh "$DST" "tailscale ip -4")
    [[ $ip =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || { echo "unexpected IP from $DST: $ip"; exit 1; }
    ssh "$SRC" "rsync -a --info=progress2 -e 'ssh -o StrictHostKeyChecking=accept-new' $SRC_MUSIC/ ${DST%@*}@$ip:/srv/jokebox/music/"
else
    echo "skipping music: it needs $((need / 1048576)) GiB, $DST has room for $(((have + free) / 1048576)) GiB"
fi

# 2. DB and covers, with the kiosk app stopped; the old DB is kept as jokebox.db.bak
compose stop
ssh "$DST" "cd /srv/jokebox/data && if [ -f jokebox.db ]; then cp jokebox.db jokebox.db.bak; fi && rm -f jokebox.db-wal jokebox.db-shm"
# sqlite's backup API: a plain file copy would miss what is still in the -wal file
backup='import sqlite3, sys
copy = sqlite3.connect("/tmp/sync.db")
sqlite3.connect("/data/jokebox.db").backup(copy)
copy.close()
sys.stdout.buffer.write(open("/tmp/sync.db", "rb").read())'
ssh "$SRC" "docker exec $CTR python -c '$backup'" | ssh "$DST" "cat > /srv/jokebox/data/jokebox.db.new"
ssh "$DST" "mv /srv/jokebox/data/jokebox.db.new /srv/jokebox/data/jokebox.db"
ssh "$SRC" "docker cp $CTR:/app/frontend/assets/covers/. -" | ssh "$DST" "tar x -C /srv/jokebox/covers"
compose start
