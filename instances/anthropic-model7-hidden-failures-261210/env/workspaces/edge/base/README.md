# edge

nginx in front of the Fjordline booking site. `/admin/` is for the office network only; from outside nginx answers 403.

- `conf/site.conf`: the server block, loaded with `./reload.sh`
- `walk/`: outside walk over the admin area, see the README there
