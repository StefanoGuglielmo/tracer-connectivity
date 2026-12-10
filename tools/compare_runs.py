"""Compare the tables of two run folders (regression check).

Usage
  python tools/compare_runs.py output/run_new path/to/reference_run [--tol 1e-12]
                                [--ignore is_cre n_cre]

For every CSV present in both folders: same columns, same rows (after sorting by
the key columns) and equal values (numbers within --tol, relative). Columns
present in only one folder are reported, not treated as differences.
Exit code 0 = identical within tolerance, 1 = differences found.
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

KEYS = ["experiment_id", "source", "target", "primary_region", "qc_reason", "region"]


def compare_tables(a, b, tol, ignore=()):
    problems = []
    only_a = [c for c in a.columns if c not in b.columns]
    only_b = [c for c in b.columns if c not in a.columns]
    notes = []
    if only_a:
        notes.append(f"columns only in first: {only_a}")
    if only_b:
        notes.append(f"columns only in second: {only_b}")
    common = [c for c in a.columns if c in b.columns and c not in ignore]
    keys = [k for k in KEYS if k in common]
    if keys:
        a = a.sort_values(keys).reset_index(drop=True)
        b = b.sort_values(keys).reset_index(drop=True)
    if len(a) != len(b):
        return [f"row count {len(a)} vs {len(b)}"], notes
    for col in common:
        x, y = a[col], b[col]
        xn, yn = pd.to_numeric(x, errors="coerce"), pd.to_numeric(y, errors="coerce")
        numeric = xn.notna().sum() == x.notna().sum() and yn.notna().sum() == y.notna().sum()
        if numeric and x.notna().any():
            both_nan = xn.isna() & yn.isna()
            close = np.isclose(xn, yn, rtol=tol, atol=0) | both_nan
            if not close.all():
                k = int((~close).sum())
                i = int(np.flatnonzero(~close.to_numpy())[0])
                problems.append(f"{col}: {k} values differ (e.g. row {i}: {x.iloc[i]} vs "
                                f"{y.iloc[i]})")
        else:
            xs = x.astype(str).str.lower().where(x.notna(), "<NA>")
            ys = y.astype(str).str.lower().where(y.notna(), "<NA>")
            if not (xs == ys).all():
                k = int((xs != ys).sum())
                i = int(np.flatnonzero((xs != ys).to_numpy())[0])
                problems.append(f"{col}: {k} values differ (e.g. row {i}: {x.iloc[i]!r} vs "
                                f"{y.iloc[i]!r})")
    return problems, notes


def compare_runs(first, second, tol=1e-12, out=print, ignore=()):
    first, second = Path(first), Path(second)
    names_a = {p.name for p in first.glob("*.csv")}
    names_b = {p.name for p in second.glob("*.csv")}
    differ = False
    for name in sorted(names_a | names_b):
        if name not in names_a or name not in names_b:
            out(f"  {name}: only in {'first' if name in names_a else 'second'} folder")
            continue
        index_col = 0 if name == "strength_median_matrix.csv" else None
        a = pd.read_csv(first / name, index_col=index_col)
        b = pd.read_csv(second / name, index_col=index_col)
        if index_col is not None:
            a, b = a.reset_index(), b.reset_index()
        problems, notes = compare_tables(a, b, tol, ignore)
        status = "DIFFERENT" if problems else "identical"
        differ |= bool(problems)
        out(f"  {name}: {status}" + (f" ({'; '.join(notes)})" if notes else ""))
        for p in problems:
            out(f"      {p}")
    return not differ


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("--tol", type=float, default=1e-12, help="relative tolerance")
    parser.add_argument("--ignore", nargs="+", default=[], help="columns not compared")
    args = parser.parse_args(argv)
    print(f"Comparing {args.first}\n     with {args.second}")
    same = compare_runs(args.first, args.second, args.tol, ignore=args.ignore)
    print("RESULT: identical" if same else "RESULT: differences found")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
