"""Injection QC.

An experiment is accepted when its dominant injection unit (partition structures, with
the selected source regions grouped) is a source region holding at least that region's
QC threshold of the injection. For each connection, an accepted experiment is used
only if its injection fraction in the target is <= max_target_spill, so labelling in
the target cannot come from cells infected there.
"""

import numpy as np
import pandas as pd

from .config import Config
from .measurements import injection_matrix, region_fraction
from .regions import all_regions, partition

PAIR_COLUMNS = ["experiment_id", "source", "target", "is_self", "target_injection_fraction",
                "included", "pair_reason", "experiment_type", "transgenic_line", "is_cre"]


def threshold_for(region, cfg: Config, thresholds=None):
    return float((thresholds or {}).get(region, cfg.qc_threshold))


def experiment_qc(unionizes, experiments, ontology, sources, targets, cfg: Config,
                  value_column, thresholds=None):
    ids = experiments["experiment_id"].tolist()
    matrix, has_records = injection_matrix(unionizes, ids, value_column)

    labels = partition(sources, ontology)
    partition_cols = [c for c in matrix.columns if c in labels]
    grouped = matrix[partition_cols].T.groupby(lambda sid: labels[sid]).sum().T

    keep = ["experiment_id", "primary_region", "primary_structure_acronym",
            "experiment_type", "transgenic_line", "is_cre", "injection_volume",
            "injection_x", "injection_y", "injection_z"]
    table = experiments[[c for c in keep if c in experiments.columns]].copy()
    for region in all_regions(sources, targets):
        table[f"inj_{region.name}"] = region_fraction(matrix, region)
    table["inj_total_summary"] = matrix[partition_cols].sum(axis=1)
    table["dominant_structure"] = grouped.idxmax(axis=1)
    table["dominant_fraction"] = grouped.max(axis=1)

    source_names = {r.name for r in sources}
    is_source = table["dominant_structure"].isin(source_names)
    applied = table["dominant_structure"].map(
        lambda name: threshold_for(name, cfg, thresholds) if name in source_names
        else cfg.qc_threshold)
    passes = table["dominant_fraction"] >= applied
    table["accepted"] = has_records & is_source & passes
    table["source"] = table["dominant_structure"].where(table["accepted"])

    table["qc_reason"] = np.select(
        [~has_records, ~is_source, ~passes],
        ["no injection records", "dominant structure not a source region",
         "below threshold"],
        default="accepted")
    table["qc_detail"] = np.select(
        [~is_source, ~passes],
        ["dominant: " + table["dominant_structure"].astype(str),
         "dominant fraction " + table["dominant_fraction"].round(4).astype(str)
         + " < " + applied.astype(str)],
        default="")
    table["qc_threshold"] = applied
    return table.reset_index(drop=True)


def pair_qc(qc_table, targets, cfg: Config):
    """Accepted experiment x target, with whether the experiment is used for it."""
    accepted = qc_table[qc_table["accepted"]]
    rows = []
    for _, exp in accepted.iterrows():
        for target in targets:
            spill = float(exp[f"inj_{target.name}"])
            is_self = target.name == exp["source"]
            if is_self:
                included, reason = True, "self (source region; not inter-regional)"
            elif spill > cfg.max_target_spill:
                included, reason = False, f"injection in target ({spill:.4f})"
            else:
                included, reason = True, "included"
            rows.append({
                "experiment_id": exp["experiment_id"], "source": exp["source"],
                "target": target.name, "is_self": is_self,
                "target_injection_fraction": spill, "included": included,
                "pair_reason": reason, "experiment_type": exp["experiment_type"],
                "transgenic_line": exp["transgenic_line"], "is_cre": exp["is_cre"]})
    pairs = pd.DataFrame(rows, columns=PAIR_COLUMNS)
    # typed even when empty, so boolean masks still work when nothing was accepted
    for col in ("is_self", "included", "is_cre"):
        pairs[col] = pairs[col].astype(bool)
    pairs["target_injection_fraction"] = pairs["target_injection_fraction"].astype(float)
    return pairs


def threshold_preview(qc_table, sources, cfg: Config, thresholds=None,
                      levels=(0.9, 0.8, 0.7, 0.6, 0.5)):
    """Per source region: injection fractions of its experiments and how many reach
    the threshold and a few lower levels."""
    rows = []
    for region in sources:
        frac = qc_table.loc[qc_table["primary_region"] == region.name,
                            f"inj_{region.name}"].astype(float)
        row = {"region": region.name, "n_experiments": int(len(frac)),
               "threshold": threshold_for(region.name, cfg, thresholds),
               "n_accepted": int((qc_table["source"] == region.name).sum()),
               "median_fraction": float(frac.median()) if len(frac) else float("nan"),
               "max_fraction": float(frac.max()) if len(frac) else float("nan")}
        for level in levels:
            row[f"n_at_{level:g}"] = int((frac >= level).sum())
        rows.append(row)
    return pd.DataFrame(rows)


def cohort_sizes(qc_table, pairs, sources, targets, cfg: Config, thresholds=None):
    rows = []
    for source in sources:
        n_accepted = int((qc_table["source"] == source.name).sum())
        for target in targets:
            cell = pairs[(pairs["source"] == source.name) & (pairs["target"] == target.name)]
            kept = cell[cell["included"]]
            n = len(kept)
            rows.append({
                "source": source.name, "target": target.name,
                "is_self": source.name == target.name,
                "qc_threshold": threshold_for(source.name, cfg, thresholds),
                "n_source_accepted": n_accepted,
                "n_excluded_target_spill": int((~cell["included"]).sum()),
                "n": n, "n_cre": int(kept["is_cre"].sum()),
                "n_wild_type": int((kept["transgenic_line"] == "wild-type").sum()),
                "n_target_defined": int((kept["experiment_type"] == "target-defined").sum()),
                "n_sypegfp": int((kept["experiment_type"] == "SypEGFP").sum()),
                "low_n": n < cfg.low_n})
    return pd.DataFrame(rows)


def rejection_summary(qc_table):
    return (qc_table.groupby(["primary_region", "qc_reason"]).size()
            .rename("n_experiments").reset_index())
