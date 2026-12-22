# SPDX-License-Identifier: MIT
"""Mine log templates from the service logs of one day in S3. Started by run_sample.sh, which sets the environment."""

import argparse
import os
import re
import time

import boto3

from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig

# the message starts after the header of each service's log format
HEADERS = {
    "zookeeper": re.compile(r"^\S+ \S+ - (?:INFO|WARN|ERROR)\s+\[.*?\] - "),
    "hdfs": re.compile(r"^\d{6} \d{6} \d+ [A-Z]+ [\w.$]+: "),
    "openstack": re.compile(r"^\S+ \S+ \S+ \d+ [A-Z]+ [\w.]+ \[.*?\] "),
}


def read_lines(bucket: str, prefix: str):
    s3 = boto3.client("s3")
    for obj in s3.list_objects_v2(Bucket=bucket, Prefix=prefix)["Contents"]:
        service = obj["Key"].rsplit("/", 1)[-1].split(".")[0]
        body = s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read()
        for line in body.decode("ascii").splitlines():
            yield service, line


def build_miner() -> TemplateMiner:
    config = TemplateMinerConfig()
    config.load(os.path.join(os.path.dirname(__file__), "..", "drain3.ini"))
    config.profiling_enabled = False
    config.drain_sim_th = float(os.environ["DRAIN_SIM_TH"])
    config.drain_depth = int(os.environ["DRAIN_DEPTH"])
    config.drain_max_clusters = int(os.environ["MAX_CLUSTERS"])
    return TemplateMiner(config=config)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args()

    miner = build_miner()
    start, count = time.time(), 0
    for service, line in read_lines(os.environ["LOG_BUCKET"], os.environ["LOG_PREFIX"]):
        miner.add_log_message(HEADERS[service].sub("", line))
        count += 1
    print(f"{count} lines, {len(miner.drain.clusters)} templates, {time.time() - start:.1f}s")
    for cluster in sorted(miner.drain.clusters, key=lambda c: -c.size)[: args.top]:
        print(f"{cluster.size:>7}  {cluster.get_template()}")


if __name__ == "__main__":
    main()
