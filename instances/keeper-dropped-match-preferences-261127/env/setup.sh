set -e
S=/var/lib/skel.d
cp -r $S /tmp/.b && chown -R dev:dev /tmp/.b && chmod -R u+rwX /tmp/.b
install -d -o dev -g dev "$(dirname "$DEST")"
su dev -c "cd /tmp && HOME=/home/dev PYTHONDONTWRITEBYTECODE=1 python3 /tmp/.b/$MAKER $WS $DEST"
rm -rf /tmp/.b $S
