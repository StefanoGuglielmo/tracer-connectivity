"""Repeat saved reference runs with the real Allen data and compare every table.

Skipped unless TC_REFERENCE_DIR points to a folder of reference runs, e.g. runs made
with an earlier version. Needs AllenSDK and the cached experiments. Runs are repeated with
the experiment types they used. Before version 2.1, target-defined (Ai75) experiments
were labelled as Cre lines, so is_cre and n_cre are not compared for older runs.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))


@pytest.mark.skipif(not os.environ.get("TC_REFERENCE_DIR"), reason="TC_REFERENCE_DIR not set")
def test_reference_runs():
    from compare_runs import compare_runs

    from tracer_connectivity import pipeline

    session = pipeline.Session()
    failures = []
    for run in sorted(Path(os.environ["TC_REFERENCE_DIR"]).iterdir()):
        if not (run / "run_parameters.json").exists():
            continue
        meta = json.loads((run / "run_parameters.json").read_text(encoding="utf-8"))
        spec = pipeline.spec_from_metadata(meta, session.ontology)
        results = pipeline.run(session, spec.sources, spec.targets,
                               thresholds=spec.region_thresholds, name=run.name,
                               cfg=spec.config(session.cfg))
        with tempfile.TemporaryDirectory() as tmp:
            pipeline.save(results, Path(tmp))
            lines = []
            old = tuple(map(int, meta.get("software_version", "1.0").split(".")[:2])) < (2, 1)
            if not compare_runs(tmp, run, tol=0, out=lines.append,
                                ignore=("is_cre", "n_cre") if old else ()):
                failures.append((run.name, lines))
    assert not failures, failures
