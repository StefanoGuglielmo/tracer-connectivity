"""Print the pip packages of a conda environment file as a requirements list."""

import sys

lines = open(sys.argv[1], encoding="utf-8").read().split("- pip:", 1)[1].splitlines()
for line in lines:
    line = line.strip()
    if line.startswith("- "):
        print(line[2:])
