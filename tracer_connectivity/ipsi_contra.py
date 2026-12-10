"""Ipsilateral and contralateral projection strength (optional analysis).

The injected hemisphere is the one holding most of the injection: the injection
fractions of the partition structures are summed per hemisphere. No experiment is
excluded on laterality; the share of the injection in the injected hemisphere is
reported for each experiment, together with the side given by the injection
coordinate when the atlas has a midline.

The same accepted experiments and experiment x target pairs as in the main analysis
are used. For each pair the projection value in the target is read in the injected
(ipsilateral) and in the other (contralateral) hemisphere; the two add up to the
hemisphere-combined value. Per experiment:

  contra/ipsi ratio   contra / ipsi; undefined when ipsi is 0
  laterality index    (contra - ipsi) / (contra + ipsi), from -1 (ipsilateral only)
                      to +1 (contralateral only); undefined when both are 0

For a self pair (target = source) the ipsilateral value is the injection site, so
only the contralateral (homotopic) value is reported.
Statistics use zero and positive values only, as in the main analysis.
"""

import numpy as np
import pandas as pd

from . import measurements
from .config import Config

VALID = ("zero", "positive")
INJECTION_SITE = "injection site"

INJECTION_COLUMNS = ["experiment_id", "source", "injection_left", "injection_right",
                     "injection_side", "side_fraction", "coordinate_side", "sides_agree"]
EXPERIMENT_COLUMNS = ["experiment_id", "source", "target", "is_self", "experiment_type",
                      "transgenic_line", "is_cre", "injection_side", "side_fraction",
                      "ipsi_value", "ipsi_state", "contra_value", "contra_state",
                      "contra_ipsi_ratio", "laterality_index"]


def injection_sides(hemi_unionizes, qc_table, partition_ids, hemispheres, value_column,
                    midline_um=None):
    """Injected hemisphere of each accepted experiment."""
    accepted = qc_table[qc_table["accepted"]].set_index("experiment_id")
    inj = hemi_unionizes[hemi_unionizes["is_injection"]
                         & hemi_unionizes["structure_id"].isin(partition_ids)]
    totals = (inj.groupby(["experiment_id", "hemisphere_id"])[value_column].sum()
              .unstack().reindex(columns=list(hemispheres)).fillna(0.0))
    hemi_of = {side: h for h, side in hemispheres.items()}
    rows = []
    for eid, exp in accepted.iterrows():
        left = float(totals.at[eid, hemi_of["left"]]) if eid in totals.index else 0.0
        right = float(totals.at[eid, hemi_of["right"]]) if eid in totals.index else 0.0
        total = left + right
        side = None if total == 0 or left == right else ("left" if left > right else "right")
        coordinate = None
        if midline_um is not None and pd.notna(exp.get("injection_z")):
            z = float(exp["injection_z"])
            coordinate = None if z == midline_um else ("left" if z < midline_um else "right")
        rows.append({
            "experiment_id": int(eid), "source": exp["source"],
            "injection_left": left / total if total else np.nan,
            "injection_right": right / total if total else np.nan,
            "injection_side": side,
            "side_fraction": max(left, right) / total if total else np.nan,
            "coordinate_side": coordinate,
            "sides_agree": (side == coordinate) if side and coordinate else None})
    return pd.DataFrame(rows, columns=INJECTION_COLUMNS)


def experiment_values(hemi_unionizes, sides, pairs, targets, hemispheres, value_column):
    """Ipsi and contra values for every included experiment x target pair."""
    ids = sides["experiment_id"].tolist()
    tables = {}
    for hemi_id, side in hemispheres.items():
        rows = hemi_unionizes[hemi_unionizes["hemisphere_id"] == hemi_id]
        tables[side] = measurements.unit_table(rows, ids, targets, value_column)
    other = {"left": "right", "right": "left"}
    side_of = sides.set_index("experiment_id")
    rows = []
    for _, pair in pairs[pairs["included"]].iterrows():
        eid = int(pair["experiment_id"])
        info = side_of.loc[eid]
        side = info["injection_side"]
        row = {**{k: pair[k] for k in ("experiment_id", "source", "target", "is_self",
                                        "experiment_type", "transgenic_line", "is_cre")},
               "injection_side": side, "side_fraction": info["side_fraction"],
               "ipsi_value": np.nan, "ipsi_state": None, "contra_value": np.nan,
               "contra_state": None, "contra_ipsi_ratio": np.nan, "laterality_index": np.nan}
        if side in other:
            ipsi, ipsi_state = tables[side].get(eid, pair["target"])
            contra, contra_state = tables[other[side]].get(eid, pair["target"])
            row.update(contra_value=contra, contra_state=contra_state)
            if pair["is_self"]:
                row["ipsi_state"] = INJECTION_SITE
            else:
                row.update(ipsi_value=ipsi, ipsi_state=ipsi_state)
                if ipsi_state in VALID and contra_state in VALID:
                    if ipsi > 0:
                        row["contra_ipsi_ratio"] = contra / ipsi
                    if ipsi + contra > 0:
                        row["laterality_index"] = (contra - ipsi) / (contra + ipsi)
        rows.append(row)
    return pd.DataFrame(rows, columns=EXPERIMENT_COLUMNS)


def _stats(series, prefix):
    numeric = series.dropna().astype(float)
    n = len(numeric)
    return {f"{prefix}_n": n,
            f"{prefix}_median": numeric.median() if n else np.nan,
            f"{prefix}_q25": numeric.quantile(0.25) if n else np.nan,
            f"{prefix}_q75": numeric.quantile(0.75) if n else np.nan}


def cell_summary(values, sides, sources, targets, cfg: Config):
    rows = []
    for source in sources:
        src_sides = sides[sides["source"] == source.name]
        for target in targets:
            cell = values[(values["source"] == source.name)
                          & (values["target"] == target.name)]
            is_self = source.name == target.name
            ipsi_ok = cell["ipsi_state"].isin(VALID)
            contra_ok = cell["contra_state"].isin(VALID)
            paired = ipsi_ok & contra_ok
            n_used = int(contra_ok.sum()) if is_self else int(paired.sum())
            rows.append({
                "source": source.name, "target": target.name, "is_self": is_self,
                "n_cohort": len(cell),
                "n_side_unknown": int(cell["injection_side"].isna().sum()),
                "n_left_injections": int((src_sides["injection_side"] == "left").sum()),
                "n_right_injections": int((src_sides["injection_side"] == "right").sum()),
                **_stats(cell.loc[ipsi_ok, "ipsi_value"], "ipsi"),
                **_stats(cell.loc[contra_ok, "contra_value"], "contra"),
                "n_paired": int(paired.sum()),
                "n_ipsi_zero": int((paired & (cell["ipsi_value"] == 0)).sum()),
                **_stats(cell["contra_ipsi_ratio"], "ratio"),
                **_stats(cell["laterality_index"], "laterality_index"),
                "low_n": n_used < cfg.low_n,
            })
    return pd.DataFrame(rows)


def median_matrix(cells, column, sources, targets):
    return (cells.pivot(index="source", columns="target", values=column)
            .reindex(index=[s.name for s in sources], columns=[t.name for t in targets]))


def analyse(hemi_unionizes, qc_table, pairs, sources, targets, partition_ids, atlas, cfg):
    sides = injection_sides(hemi_unionizes, qc_table, partition_ids, atlas.hemispheres,
                            atlas.value_column, atlas.midline_um)
    values = experiment_values(hemi_unionizes, sides, pairs, targets, atlas.hemispheres,
                               atlas.value_column)
    cells = cell_summary(values, sides, sources, targets, cfg)
    return {"ipsi_contra_injections": sides,
            "ipsi_contra_experiments": values,
            "ipsi_contra_cells": cells,
            "ipsi_median_matrix": median_matrix(cells, "ipsi_median", sources, targets),
            "contra_median_matrix": median_matrix(cells, "contra_median", sources, targets)}
