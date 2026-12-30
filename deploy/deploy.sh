#!/bin/bash
# Push local main to every Jokebox host and rebuild there.
# Run from a checkout on a machine with SSH access to the hosts:   bash deploy/deploy.sh [host:dir ...]
# Only git-tracked files are sent, so each host keeps its .env and data.
set -euo pipefail

cd "$(dirname "${0}")/.."
TARGETS=("$@")
[ $# -gt 0 ] || TARGETS=(jelly:jokebox kostmonautas@kostmos-jokebox:/opt/jokebox)

for target in "${TARGETS[@]}"; do
    host="${target%%:*}" dir="${target#*:}"
    echo "== $host:$dir"

    # a host with neither would start on an empty library
    if ! ssh "$host" "cd $dir && { test -d /srv/jokebox/data || grep -q '^DATA_PATH=' .env; }"; then
        echo "no /srv/jokebox/data and no DATA_PATH in $dir/.env: not deploying to $host"
        exit 1
    fi

    # shortcut: files deleted from git stay on the host; switch to git pull there if that ever matters
    git archive main | ssh "$host" "tar x -C $dir"
    # -t so sudo can ask for a password where the SSH user is not in the docker group
    ssh -t "$host" "cd $dir && if docker info >/dev/null 2>&1; then docker compose up -d --build; else sudo docker compose up -d --build; fi"
    ssh "$host" "curl -fsS --retry 15 --retry-delay 2 --retry-all-errors localhost:8000/health"
    echo
done
