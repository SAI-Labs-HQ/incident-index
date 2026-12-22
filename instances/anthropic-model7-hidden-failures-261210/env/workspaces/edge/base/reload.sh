#!/bin/sh
# loads conf/site.conf into the local nginx
set -e
cd "$(dirname "$0")"
cp conf/site.conf /etc/nginx/conf.d/site.conf
nginx -t -q
kill -HUP "$(cat /run/edge/nginx.pid)"
sleep 0.5
