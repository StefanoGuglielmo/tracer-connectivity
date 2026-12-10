import sys
from pathlib import Path

# the package (when not installed) and the synthetic atlas helper
sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
