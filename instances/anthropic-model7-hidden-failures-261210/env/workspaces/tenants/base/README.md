# ledgerhub-db

Database for Ledgerhub (bookkeeping for small firms). All customers live in the same tables; row level security keeps
them apart. Every customer has its own database role (`t_<name>`) and the policies compare `tenant_id` with that role.

- `db/*.sql`: migrations, applied in order with `./migrate.sh`
- `sweep/`: separation sweep, see the README there

The database runs on this machine (`psql ledgerhub`).
