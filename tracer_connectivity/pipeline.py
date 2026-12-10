"""Analysis pipeline shared by the command line and the GUI.

    session = Session(cfg)
    loaded = load(session, sources, targets)          # downloads what is not cached
    threshold_preview(loaded, cfg)                    # optional: per-region QC check
    results = analyse(loaded, cfg, thresholds)
    save(results, out_dir)
"""

import json
from datetime import datetime

import numpy as np
import pandas as pd

from . import (__version__, anatomy, ipsi_contra, measurements, profile, provenance, qc, rank,
               regions, strength)
from .atlas import Cancelled, open_atlas
from .config import Config, RunSpec
from .ontology import Ontology

EXPERIMENT_COLUMNS = [
    "experiment_id", "primary_region", "primary_structure_id", "primary_structure_acronym",
    "experiment_type", "transgenic_line", "is_cre", "injection_volume", "injection_x",
    "injection_y", "injection_z", "specimen_name", "strain", "gender",
]


class LoadError(RuntimeError):
    pass


class Session:
    """Atlas, ontology and experiment catalogue, loaded once and reused across runs."""

    def __init__(self, cfg=None, atlas=None):
        self.cfg = cfg or Config()
        self.atlas = atlas or open_atlas(self.cfg)
        self._ontology = None
        self._catalogue = None

    @property
    def ontology(self):
        if self._ontology is None:
            self._ontology = Ontology(self.atlas.structures(), self.atlas.excluded_structures)
        return self._ontology

    @property
    def catalogue(self):
        if self._catalogue is None:
            self._catalogue = self.atlas.experiments()
        return self._catalogue

    def region_catalogue(self, excluded_types=()):
        """Selectable regions with the number of experiments injected in each."""
        onto = self.ontology
        usable = self.catalogue[usable_experiments(self.catalogue, excluded_types)]
        counts = onto.experiment_counts(usable["primary_structure_id"])
        part = onto.partition_ids()
        # root and grey cover the whole brain, which leaves nothing to rank against
        selectable = {s for s in onto.selectable_ids() if not part <= onto.descendants(s)}
        rows = []
        for sid in selectable:
            path = onto.id_path(sid)
            rows.append({"structure_id": sid, "acronym": onto.acronym(sid),
                         "name": onto.name(sid), "depth": len(path),
                         "parent_id": next((p for p in reversed(path[:-1]) if p in selectable),
                                           None),
                         "n_experiments": int(counts.get(sid, 0)),
                         "is_partition": sid in part})
        return pd.DataFrame(rows).sort_values(["depth", "acronym"]).reset_index(drop=True)


def usable_experiments(catalogue, excluded_types=()):
    """Mask of catalogue rows whose experiment type is not excluded."""
    if "experiment_type" not in catalogue:
        return catalogue["experiment_id"].notna()
    return ~catalogue["experiment_type"].isin(excluded_types)


def select_experiments(catalogue, ontology, sources, excluded_types=()):
    """Experiments whose primary injection lies in a source region, without the
    excluded experiment types."""
    catalogue = catalogue[usable_experiments(catalogue, excluded_types)]
    region_of = {}
    for region in sources:
        for member in region.ids:
            for sid in ontology.descendants(member):
                region_of[sid] = region.name
    table = catalogue.copy()
    table["primary_region"] = table["primary_structure_id"].map(region_of)
    table = table[table["primary_region"].notna()].copy()
    table["primary_structure_acronym"] = table["primary_structure_id"].map(
        lambda s: ontology.acronym(s) if s in ontology else None)
    line = table["transgenic_line"].fillna("").astype(str).str.strip()
    table["transgenic_line"] = line.where(line != "", "wild-type")
    if "is_cre" not in table:
        table["is_cre"] = line != ""
    if "experiment_type" not in table:
        table["experiment_type"] = "standard"
    columns = [c for c in EXPERIMENT_COLUMNS if c in table.columns]
    return table[columns].sort_values("experiment_id").set_index("experiment_id", drop=False)


def excluded_counts(catalogue, ontology, sources, excluded_types):
    """Number of experiments of each excluded type in the source regions."""
    everything = select_experiments(catalogue, ontology, sources)
    if "experiment_type" not in everything:
        return {}
    counts = everything["experiment_type"].value_counts()
    return {t: int(counts[t]) for t in excluded_types if counts.get(t, 0)}


def excluded_ids(catalogue, ontology, sources, excluded_types):
    """IDs of the experiments of each excluded type in the source regions."""
    everything = select_experiments(catalogue, ontology, sources)
    if "experiment_type" not in everything:
        return {}
    return {t: sorted(int(e) for e in everything.loc[everything["experiment_type"] == t,
                                                      "experiment_id"])
            for t in excluded_types if (everything["experiment_type"] == t).any()}


def describe_excluded(counts):
    return ", ".join(f"{n} {t}" for t, n in counts.items())


def plan(session, source_specs, target_specs=None, cfg=None):
    """Validate the regions and count experiments to load and download."""
    cfg = cfg or session.cfg
    sources, targets = regions.resolve(source_specs, target_specs, session.ontology)
    experiments = select_experiments(session.catalogue, session.ontology, sources,
                                     cfg.excluded_types())
    missing = session.atlas.missing_from_cache(experiments["experiment_id"])
    counts = experiments["primary_region"].value_counts()
    return {"sources": sources, "targets": targets,
            "n_experiments": len(experiments), "n_to_download": len(missing),
            "excluded": excluded_counts(session.catalogue, session.ontology, sources,
                                        cfg.excluded_types()),
            "minutes_to_download": len(missing) * session.atlas.seconds_per_download / 60,
            "anatomy_ready": session.atlas.coronal_ready(),
            "per_region": {r.name: int(counts.get(r.name, 0)) for r in sources}}


def load(session, source_specs, target_specs=None, log=None, on_progress=None,
         should_stop=None, cfg=None):
    log = log or (lambda message: None)
    cfg = cfg or session.cfg
    onto = session.ontology
    sources, targets = regions.resolve(source_specs, target_specs, onto)
    log(f"Sources: {[r.name for r in sources]}; targets: {[r.name for r in targets]}")
    experiments = select_experiments(session.catalogue, onto, sources, cfg.excluded_types())
    excluded = excluded_counts(session.catalogue, onto, sources, cfg.excluded_types())
    log(f"{len(experiments)} experiments with primary injection in the source regions"
        + (f" (excluded: {describe_excluded(excluded)})" if excluded else ""))
    if experiments.empty:
        raise LoadError("No experiment has its primary injection in the source regions.")
    by_hemisphere = cfg.ipsi_contra
    if by_hemisphere and not session.atlas.hemispheres:
        raise LoadError("This atlas has no separate data for each hemisphere.")
    members = {sid for r in regions.all_regions(sources, targets) for sid in r.ids}
    unionizes, failed = session.atlas.unionizes(
        experiments["experiment_id"].tolist(), sorted(onto.partition_ids() | members),
        log=log, on_progress=on_progress, should_stop=should_stop,
        by_hemisphere=by_hemisphere)
    if not failed.empty:
        raise LoadError(f"{len(failed)} experiments failed to load: "
                        f"{failed.to_dict('records')}")
    hemi_unionizes = None
    if by_hemisphere:
        single = unionizes["hemisphere_id"].isin(list(session.atlas.hemispheres))
        hemi_unionizes = unionizes[single].reset_index(drop=True)
        unionizes = unionizes[~single].reset_index(drop=True)
    return {"session": session, "sources": sources, "targets": targets,
            "specs": (list(source_specs), list(target_specs) if target_specs else None),
            "experiments": experiments, "unionizes": unionizes,
            "hemisphere_unionizes": hemi_unionizes,
            "excluded_types": cfg.excluded_types(), "excluded": excluded,
            "excluded_ids": excluded_ids(session.catalogue, onto, sources,
                                         cfg.excluded_types())}


def _qc_table(loaded, cfg, thresholds):
    session = loaded["session"]
    return qc.experiment_qc(loaded["unionizes"], loaded["experiments"], session.ontology,
                            loaded["sources"], loaded["targets"], cfg,
                            session.atlas.value_column, thresholds)


def threshold_preview(loaded, cfg, thresholds=None):
    return qc.threshold_preview(_qc_table(loaded, cfg, thresholds), loaded["sources"], cfg,
                                thresholds)


def analyse(loaded, cfg, thresholds=None, log=None, name=""):
    log = log or (lambda message: None)
    cfg.validate()
    if cfg.excluded_types() != loaded["excluded_types"]:
        raise ValueError("The data were loaded with a different choice of experiment types; "
                         "load them again.")
    if cfg.ipsi_contra and loaded.get("hemisphere_unionizes") is None:
        raise ValueError("The data were loaded without the ipsi/contra option; "
                         "load them again.")
    session = loaded["session"]
    atlas, onto = session.atlas, session.ontology
    sources, targets = loaded["sources"], loaded["targets"]
    unionizes = loaded["unionizes"]
    thresholds = {r.name: qc.threshold_for(r.name, cfg, thresholds) for r in sources}
    special = {k: v for k, v in thresholds.items() if v != cfg.qc_threshold}
    if special:
        log(f"Region-specific QC thresholds: {special} (default {cfg.qc_threshold})")

    log("Running injection QC, strength and rank")
    qc_table = _qc_table(loaded, cfg, thresholds)
    pairs = qc.pair_qc(qc_table, targets, cfg)
    units = regions.pool_units(sources, targets, onto)
    table = measurements.unit_table(unionizes, loaded["experiments"]["experiment_id"].tolist(),
                                    units, atlas.value_column)
    values = strength.experiment_values(table, pairs)
    strength_cells = strength.cell_summary(values, sources, targets, cfg)
    ranks = rank.experiment_ranks(table, pairs)
    lateral = {}
    if cfg.ipsi_contra:
        log("Measuring ipsilateral and contralateral projections")
        lateral = ipsi_contra.analyse(loaded["hemisphere_unionizes"], qc_table, pairs, sources,
                                      targets, onto.partition_ids(), atlas, cfg)
        sides = lateral["ipsi_contra_injections"]
        disagree = int(sides["sides_agree"].eq(False).sum())
        if disagree:
            log(f"{disagree} injections: the injected hemisphere from the injection volumes "
                "differs from the side of the injection coordinate (see "
                "ipsi_contra_injections.csv)")
    log("Computing brain-wide target profiles")
    target_profile = profile.target_profile(unionizes, qc_table, table, onto, sources, targets,
                                            cfg, atlas.value_column)
    log("Preparing coronal atlas sections")
    try:
        anatomy_arrays = anatomy.coronal_units(atlas, onto, units, log)
    except Exception as error:      # optional: only figures 8 and 9 need the sections
        log(f"Atlas sections not available ({error!r}); coronal figures will be skipped.")
        anatomy_arrays = None

    no_data = [r.name for r in sources if not (qc_table["source"] == r.name).any()]
    for region in no_data:
        log(f"WARNING: no experiment of {region} passed injection QC.")
    spec = RunSpec(sources=loaded["specs"][0], targets=loaded["specs"][1], name=name,
                   qc_threshold=cfg.qc_threshold, region_thresholds=special,
                   max_target_spill=cfg.max_target_spill, low_n=cfg.low_n,
                   include_target_defined=cfg.include_target_defined,
                   include_sypegfp=cfg.include_sypegfp, ipsi_contra=cfg.ipsi_contra)
    results = {
        "experiment_qc": qc_table,
        "pair_qc": pairs,
        "cohort_sizes": qc.cohort_sizes(qc_table, pairs, sources, targets, cfg, thresholds),
        "rejections": qc.rejection_summary(qc_table),
        "strength_experiments": values,
        "strength_cells": strength_cells,
        "strength_median_matrix": strength.median_matrix(strength_cells, sources, targets),
        "rank_experiments": ranks,
        "rank_cells": rank.cell_summary(ranks, sources, targets, cfg),
        "target_profile": target_profile,
        **lateral,
        "metadata": {
            "created": datetime.now().isoformat(timespec="seconds"),
            "software_version": __version__,
            "name": name,
            "sources": {r.name: list(r.ids) for r in sources},
            "targets": {r.name: list(r.ids) for r in targets},
            "qc_thresholds": thresholds,
            "excluded_structures": list(atlas.excluded_structures.values()),
            "rank_pool_size": len(units),
            "n_experiments_considered": int(len(loaded["experiments"])),
            "excluded_experiments": loaded["excluded"],
            "sources_without_data": no_data,
            "value_label": atlas.value_label,
            "atlas": atlas.describe(),
            "config": cfg.as_metadata(),
            "spec": spec.to_dict(),
        },
    }
    if anatomy_arrays is not None:
        results["anatomy_arrays"] = anatomy_arrays
    log("Recording data provenance (checksums of the input files)")
    results["manifest"] = provenance.build(results, loaded)
    return results


def run(session, source_specs, target_specs=None, thresholds=None, log=None, name="",
        cfg=None):
    """Load and analyse without the interactive threshold step."""
    cfg = cfg or session.cfg
    loaded = load(session, source_specs, target_specs, log, cfg=cfg)
    return analyse(loaded, cfg, thresholds, log, name=name)


class RunLog:
    """Keeps log messages for run_log.txt and passes them on."""

    def __init__(self, forward=None):
        self.lines, self.forward = [], forward

    def __call__(self, message):
        self.lines.append(f"{datetime.now():%H:%M:%S}  {message}")
        if self.forward:
            self.forward(message)


def save(results, out_dir, log_lines=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, table in results.items():
        if name == "anatomy_arrays":
            np.savez_compressed(out_dir / "anatomy.npz", **table)
            written.append("anatomy.npz")
        elif name not in ("metadata", "manifest"):
            table.to_csv(out_dir / f"{name}.csv", index=name.endswith("_matrix"))
            written.append(f"{name}.csv")
    with open(out_dir / "run_parameters.json", "w", encoding="utf-8") as handle:
        json.dump(results["metadata"], handle, indent=2)
    written.append("run_parameters.json")
    if log_lines:
        (out_dir / "run_log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        written.append("run_log.txt")
    if "manifest" in results:
        provenance.write(results["manifest"], out_dir, written)
    return out_dir


def spec_from_metadata(meta, ontology):
    """RunSpec of a saved run, including runs made before version 2.1."""
    if "spec" in meta:
        return RunSpec.from_dict(meta)

    def spec(name, ids):
        members = "+".join(ontology.acronym(i) for i in ids)
        return members if len(ids) == 1 and members == name else f"{name}={members}"

    default = meta["config"]["qc_threshold"]
    sources = [spec(k, v) for k, v in meta["sources"].items()]
    targets = [spec(k, v) for k, v in meta["targets"].items()]
    return RunSpec(sources=sources, targets=None if targets == sources else targets,
                   qc_threshold=default, include_target_defined=True, include_sypegfp=True,
                   region_thresholds={k: v for k, v in meta.get("qc_thresholds", {}).items()
                                      if v != default})


def load_spec(path):
    """RunSpec from a settings file or a run_parameters.json."""
    with open(path, encoding="utf-8") as handle:
        return RunSpec.from_dict(json.load(handle))


def save_spec(spec, path):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(spec.to_dict(), handle, indent=2)


__all__ = ["Session", "LoadError", "Cancelled", "plan", "load", "threshold_preview",
           "analyse", "run", "save", "RunLog", "spec_from_metadata", "load_spec", "save_spec"]
