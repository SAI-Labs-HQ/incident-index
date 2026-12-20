# shared-cache

One Redis for all shop services. Each service has its own login and its own key prefix and may only touch its own keys.

- `acl/users.acl`: logins and key patterns, loaded with `./apply.sh`
- `acl/seed.txt`: keys that exist in every environment
- `probe/`: boundary probe, see the README there
