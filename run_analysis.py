"""Injection QC, projection strength and rank for any set of brain regions.

    python run_analysis.py --help
    python run_analysis.py --list-regions retrosplenial
    python run_analysis.py --sources ENT RSP --figures
"""

import sys

from tracer_connectivity.cli import analyse_main

if __name__ == "__main__":
    sys.exit(analyse_main())
