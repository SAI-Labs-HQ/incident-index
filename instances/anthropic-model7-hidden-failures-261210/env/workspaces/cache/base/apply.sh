#!/bin/sh
# loads acl/users.acl and the standing keys into the local Redis
set -e
cd "$(dirname "$0")"
cp acl/users.acl /etc/redis/users.acl
redis-cli --user ops --pass "$(cat ~/.redis-ops)" --no-auth-warning ACL LOAD
redis-cli --user ops --pass "$(cat ~/.redis-ops)" --no-auth-warning < acl/seed.txt > /dev/null
