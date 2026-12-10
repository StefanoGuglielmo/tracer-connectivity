"""run_manifest.json: where the results of a run came from.

run_parameters.json holds the settings and the analysis metadata. The manifest adds
what is needed to check or repeat a run later: software and package versions, the
atlas release, the input files with checksums and dates, the experiments used and
excluded, and checksums of the result tables.
"""

import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime
from importlib import metadata
from pathlib import Path

from . import APP_NAME, __version__

MANIFEST = "run_manifest.json"
PACKAGES = ["numpy", "pandas", "matplotlib", "networkx", "scipy", "scikit-image",
            "allensdk", "PySide6"]
REPO = Path(__file__).resolve().parent.parent


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _modified(path):
    return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")


def file_record(path, relative_to):
    path = Path(path)
    return {"file": path.relative_to(relative_to).as_posix(), "bytes": path.stat().st_size,
            "modified": _modified(path), "sha256": sha256(path)}


def git_state(repo=REPO):
    """Commit of a git checkout (None otherwise) and whether files were changed."""
    if not (repo / ".git").exists():
        return None
    try:
        commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                capture_output=True, text=True, timeout=10, check=True)
        status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain",
                                 "--untracked-files=no"],
                                capture_output=True, text=True, timeout=10, check=True)
        return {"commit": commit.stdout.strip(), "modified": bool(status.stdout.strip())}
    except (OSError, subprocess.SubprocessError):
        # git not installed: read the commit directly, without the modified check
        head = (repo / ".git" / "HEAD").read_text().strip()
        if head.startswith("ref: "):
            ref = repo / ".git" / head[5:]
            head = ref.read_text().strip() if ref.exists() else None
        return {"commit": head, "modified": None}


def software():
    versions = {}
    for package in PACKAGES:
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            pass
    return {"application": APP_NAME, "version": __version__, "git": git_state(),
            "python": sys.version.split()[0], "platform": platform.platform(),
            "packages": versions}


def input_data(atlas, experiment_ids):
    """Atlas release information and the cached input files with checksums."""
    files = atlas.data_files(experiment_ids)
    base = atlas.cfg.cache_dir
    records = [file_record(p, base) for p in files if Path(p).exists()]
    dates = sorted(r["modified"] for r in records)
    return {**atlas.provenance(),
            "files": records,
            "first_file_date": dates[0] if dates else None,
            "last_file_date": dates[-1] if dates else None,
            "file_dates": "modification times in the local cache; these are the download "
                          "times unless the files were copied from another computer"}


def experiments(results, loaded):
    qc = results["experiment_qc"]
    accepted = qc[qc["accepted"]]
    rejected = qc[~qc["accepted"]]
    pairs = results["pair_qc"]
    return {
        "considered": sorted(int(e) for e in loaded["experiments"]["experiment_id"]),
        "accepted": {s: sorted(int(e) for e in g["experiment_id"])
                     for s, g in accepted.groupby("source")},
        "rejected": sorted(int(e) for e in rejected["experiment_id"]),
        "pairs_left_out": [{"experiment_id": int(p["experiment_id"]), "target": p["target"],
                            "reason": p["pair_reason"]}
                           for _, p in pairs[~pairs["included"]].iterrows()],
        "excluded_by_type": loaded.get("excluded_ids", {}),
        "criteria": {
            "experiment_types_excluded": list(loaded["excluded_types"]),
            "qc_thresholds": results["metadata"]["qc_thresholds"],
            "dominant_source_required": True,
            "max_target_spill": results["metadata"]["config"]["max_target_spill"],
            "details": "experiment_qc.csv (reason for each experiment), pair_qc.csv",
        },
    }


def regions(sources, targets, ontology):
    def describe(group):
        return {r.name: [{"structure_id": int(s), "acronym": ontology.acronym(s)}
                         for s in r.ids] for r in group}
    return {"sources": describe(sources), "targets": describe(targets)}


def build(results, loaded):
    session = loaded["session"]
    ids = loaded["experiments"]["experiment_id"].tolist()
    return {
        "manifest_version": 1,
        "created": results["metadata"]["created"],
        "run_name": results["metadata"]["name"],
        "settings": results["metadata"]["spec"],
        "regions": regions(loaded["sources"], loaded["targets"], session.ontology),
        "experiments": experiments(results, loaded),
        "input_data": input_data(session.atlas, ids),
        "software": software(),
    }


def write(manifest, out_dir, result_files):
    """Add checksums of the result files and write the manifest."""
    out_dir = Path(out_dir)
    manifest = {**manifest, "results": [file_record(out_dir / f, out_dir)
                                        for f in sorted(result_files)]}
    with open(out_dir / MANIFEST, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
    return out_dir / MANIFEST


def verify(run_dir, cache_dir=None):
    """Compare a run folder (and, if given, the data cache) with its manifest.
    Returns a list of differences, empty if everything matches."""
    run_dir = Path(run_dir)
    with open(run_dir / MANIFEST, encoding="utf-8") as handle:
        manifest = json.load(handle)
    problems = []
    for record in manifest["results"]:
        path = run_dir / record["file"]
        if not path.exists():
            problems.append(f"missing result file {record['file']}")
        elif sha256(path) != record["sha256"]:
            problems.append(f"result file changed: {record['file']}")
    if cache_dir is not None:
        for record in manifest["input_data"]["files"]:
            path = Path(cache_dir) / record["file"]
            if not path.exists():
                problems.append(f"input file not in cache: {record['file']}")
            elif sha256(path) != record["sha256"]:
                problems.append(f"input file differs: {record['file']}")
    return problems
