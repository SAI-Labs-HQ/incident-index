FROM python:3.12-slim-bookworm
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends git ripgrep jq faketime procps less tree file >/dev/null \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir -q pyyaml==6.0.2
RUN useradd -m -u 1000 -s /bin/bash agent
WORKDIR /home/agent
CMD ["sleep", "infinity"]
