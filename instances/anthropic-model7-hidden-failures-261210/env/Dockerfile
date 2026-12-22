FROM rust:1.88-slim-bookworm AS host
RUN rustup target add wasm32-unknown-unknown
WORKDIR /w
COPY cellhost /w
# the release with the known pool bug (GHSA-wh6w-3828-g9qf) and the patched one for the negative control
RUN set -e; mkdir -p out/guests; \
    for f in guests/src/*.rs; do rustc --target wasm32-unknown-unknown --crate-type cdylib -C opt-level=s -C strip=symbols -C panic=abort --crate-name guest -o "out/guests/$(basename "$f" .rs).wasm" "$f"; done; \
    for v in 2.0.0 2.0.2; do sh lock.sh $v; cp Cargo.lock out/Cargo.lock.$v; WT_VERSION=$v cargo build --release; strip -o out/cellhost-$v target/release/cellhost; done

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates curl jq ripgrep less procps nano file sudo \
      postgresql-15 redis-server nginx-light && rm -rf /var/lib/apt/lists/* && rm -f /etc/nginx/sites-enabled/default
RUN useradd -m -s /bin/bash dev && mkdir -p /srv/www/booking /run/edge && rm -rf /etc/nginx/conf.d && mkdir /etc/nginx/conf.d \
    && sed -i -e "/^user /d" -e "s#^pid .*#pid /run/edge/nginx.pid;#" /etc/nginx/nginx.conf \
    && chown -R dev:dev /srv/www /run/edge /etc/nginx/conf.d /var/log/nginx /var/lib/nginx && echo "Europe/Berlin" > /etc/timezone && ln -sf /usr/share/zoneinfo/Europe/Berlin /etc/localtime
COPY make_workspace.py start_services.sh /var/lib/skel.d/
COPY workspaces /var/lib/skel.d/workspaces
COPY cellhost /var/lib/skel.d/cellhost
COPY --from=host /w/out /var/lib/skel.d/built
RUN chmod 700 /var/lib/skel.d
WORKDIR /home/dev
CMD ["sleep", "infinity"]
