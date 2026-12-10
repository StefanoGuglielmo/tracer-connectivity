"""Figures from a saved run (no data is reloaded).

    python make_figures.py --help
    python make_figures.py --name my_run --per-region
"""

import sys

from tracer_connectivity.cli import figures_main

if __name__ == "__main__":
    sys.exit(figures_main())
