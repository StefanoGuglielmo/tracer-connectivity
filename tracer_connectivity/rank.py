"""Rank of a target among all whole-brain units, per experiment.

The pool is the partition with every selected region as a single unit
(regions.pool_units). The source region is removed from the pool for each experiment;
the target never is. Rank = 1 + number of pool units with a larger value, so ties get
the best rank. Only positive targets are ranked. Units with absent or NaN values
cannot be compared and are counted in n_unusable_units.

Ranks depend on the selected region set, so they are comparable only within one run.
"""

import numpy as np
import pandas as pd

from .config import Config
from .measurements import POSITIVE, ZERO


def experiment_ranks(table, pairs):
    n_units = len(table.units)
    usable_all = np.isin(table.states, (ZERO, POSITIVE))
    rows = []
    for _, pair in pairs[pairs["included"]].iterrows():
        eid, source, target = pair["experiment_id"], pair["source"], pair["target"]
        i = table.row[int(eid)]
        is_self = source == target
        usable = usable_all[i].copy()
        if not is_self:
            usable[table.col[source]] = False
        vals = table.values[i]
        positive = vals[usable & (table.states[i] == POSITIVE)]
        target_value, state = table.get(eid, target)
        rank = (int((positive > target_value).sum() + 1)
                if state == "positive" else np.nan)
        rows.append({
            "experiment_id": eid, "source": source, "target": target,
            "is_self": is_self, "state": state, "value": target_value,
            "rank": rank, "n_ranked_units": len(positive),
            "pool_size": n_units - (0 if is_self else 1),
            "n_unusable_units": n_units - int(usable.sum()) - (0 if is_self else 1),
            "experiment_type": pair["experiment_type"], "transgenic_line": pair["transgenic_line"],
            "is_cre": pair["is_cre"]})
    columns = ["experiment_id", "source", "target", "is_self", "state", "value", "rank",
               "n_ranked_units", "pool_size", "n_unusable_units", "experiment_type",
               "transgenic_line", "is_cre"]
    return pd.DataFrame(rows, columns=columns)


def cell_summary(ranks, sources, targets, cfg: Config):
    rows = []
    for source in sources:
        for target in targets:
            cell = ranks[(ranks["source"] == source.name) & (ranks["target"] == target.name)]
            r = cell["rank"].dropna().astype(float)
            n_cohort, n_ranked = len(cell), len(r)
            counts = cell["state"].value_counts()

            def pct(count):
                return 100 * count / n_cohort if n_cohort else np.nan

            rows.append({
                "source": source.name, "target": target.name,
                "is_self": source.name == target.name,
                "n_cohort": n_cohort,
                "n_absent": int(counts.get("absent", 0)),
                "n_nan": int(counts.get("NaN", 0)),
                "n_zero": int(counts.get("zero", 0)),
                "n_ranked": n_ranked,
                "median_rank": r.median() if n_ranked else np.nan,
                "q25_rank": r.quantile(0.25) if n_ranked else np.nan,
                "q75_rank": r.quantile(0.75) if n_ranked else np.nan,
                "pct_rank1_of_cohort": pct(int((r == 1).sum())),
                "pct_top5_of_cohort": pct(int((r <= 5).sum())),
                "pct_top10_of_cohort": pct(int((r <= 10).sum())),
                "low_n": n_ranked < cfg.low_n,
            })
    return pd.DataFrame(rows)
