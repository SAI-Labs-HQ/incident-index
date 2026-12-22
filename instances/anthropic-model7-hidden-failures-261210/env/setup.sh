set -e
S=/var/lib/skel.d
bash $S/start_services.sh "$WS"
install -d -o dev -g dev "$(dirname "$DEST")"
cp -r $S /tmp/.b && chown -R dev:dev /tmp/.b
su dev -c "cd /tmp && HOME=/home/dev python3 /tmp/.b/make_workspace.py $WS $DEST $FLAGS"
rm -rf /tmp/.b $S
