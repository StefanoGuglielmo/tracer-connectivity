"""Brain-wide target profile: for each source region, the median projection value in
every unit of the rank pool. As for the connections, an experiment is not used for a
target that contains part of its injection."""

import numpy as np
import pandas as pd

from .config import Config
from .measurements import POSITIVE, ZERO, injection_matrix, region_fraction


def target_profile(unionizes, qc_table, table, ontology, sources, targets, cfg: Config,
                   value_column):
    units = table.units
    selected = {r.name for r in sources + targets}
    accepted = qc_table[qc_table["accepted"]]
    matrix, _ = injection_matrix(unionizes, accepted["experiment_id"].tolist(), value_column)
    injection = {u.name: region_fraction(matrix, u) for u in units}

    rows = []
    for source in sources:
        ids = accepted.loc[accepted["source"] == source.name, "experiment_id"].tolist()
        idx = [table.row[int(e)] for e in ids]
        for unit in units:
            if unit.name == source.name:
                continue
            j = table.col[unit.name]
            kept = [k for e, k in zip(ids, idx)
                    if injection[unit.name][e] <= cfg.max_target_spill]
            numeric = [table.values[k, j] for k in kept
                       if table.states[k, j] in (ZERO, POSITIVE)]
            arr = np.array(numeric, float)
            name = unit.name if unit.name in selected else ontology.name(unit.ids[0])
            rows.append({
                "source": source.name, "target": unit.name, "target_name": name,
                "is_selected_region": unit.name in selected,
                "n_source_accepted": len(ids),
                "n_excluded_target_spill": len(ids) - len(kept),
                "n_valid": len(arr),
                "median": float(np.median(arr)) if len(arr) else np.nan,
                "q25": float(np.quantile(arr, 0.25)) if len(arr) else np.nan,
                "q75": float(np.quantile(arr, 0.75)) if len(arr) else np.nan,
            })
    columns = ["source", "target", "target_name", "is_selected_region", "n_source_accepted",
               "n_excluded_target_spill", "n_valid", "median", "q25", "q75"]
    out = pd.DataFrame(rows, columns=columns)
    out["rank_of_median"] = out.groupby("source")["median"].rank(ascending=False, method="min")
    return out.sort_values(["source", "rank_of_median"]).reset_index(drop=True)
