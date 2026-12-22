#!/bin/sh
set -e
rsync -a --delete --exclude .git ./ "deploy@app-01:/srv/shipping/$1/"
ssh deploy@app-01 "cd /srv/shipping/$1 && ./apply_migrations && systemctl restart shipping"
