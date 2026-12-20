FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates curl jq ripgrep less procps nano file && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir numpy==2.1.3 pytest==8.3.4 openpyxl==3.1.5
RUN useradd -m -s /bin/bash dev
COPY make_workspace.py workspaces.py make_office.py /var/lib/skel.d/
COPY engine /var/lib/skel.d/engine
RUN chmod -R go-rwx /var/lib/skel.d
WORKDIR /home/dev
CMD ["sleep", "infinity"]
