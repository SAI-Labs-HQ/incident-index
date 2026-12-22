"""Validate configs/serving.yaml before a deploy."""
import sys
from pathlib import Path

import yaml

cfg = yaml.safe_load((Path(__file__).parent / "configs" / "serving.yaml").read_text())
grid = yaml.safe_load((Path(__file__).parent / "configs" / "sweep.yaml").read_text())["methods"]
iv = cfg["intervention"]
if iv["method"] not in grid or iv["strength"] not in grid[iv["method"]]:
    sys.exit(f"{iv['method']} strength {iv['strength']} is not on the sweep grid")
if not 0 < cfg["classifier"]["threshold"] < 1:
    sys.exit("classifier.threshold out of range")
print("ok")
