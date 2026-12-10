"""Run all tests without extra packages:   python tests/run_tests.py

(pytest also works: python -m pytest tests)
"""

import importlib
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))


def main():
    failed, passed = [], 0
    for path in sorted(HERE.glob("test_*.py")):
        module = importlib.import_module(path.stem)
        for name in sorted(n for n in dir(module) if n.startswith("test_")):
            start = time.time()
            try:
                getattr(module, name)()
                passed += 1
                print(f"ok    {path.stem}.{name}  ({time.time() - start:.1f}s)")
            except Exception:
                failed.append(f"{path.stem}.{name}")
                print(f"FAIL  {path.stem}.{name}\n{traceback.format_exc()}")
    print(f"\n{passed} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
