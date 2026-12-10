"""Projection strength: the atlas projection value (Allen: normalized_projection_volume),
without further normalisation. Statistics use zero and positive values only;
n_valid is reported with each of them."""

import numpy as np
import pandas as pd

from .config import Config


def experiment_values(table, pairs):
    rows = []
    for _, pair in pairs[pairs["included"]].iterrows():
        value, state = table.get(pair["experiment_id"], pair["target"])
        rows.append({**pair.to_dict(), "value": value, "state": state})
    return pd.DataFrame(rows, columns=list(pairs.columns) + ["value", "state"])


def cell_summary(values, sources, targets, cfg: Config):
    rows = []
    for source in sources:
        for target in targets:
            cell = values[(values["source"] == source.name) & (values["target"] == target.name)]
            valid = cell[cell["state"].isin(["zero", "positive"])]
            numeric = valid["value"].astype(float)
            n_valid = len(numeric)
            counts = cell["state"].value_counts()
            rows.append({
                "source": source.name, "target": target.name,
                "is_self": source.name == target.name,
                "n_cohort": len(cell),
                "n_absent": int(counts.get("absent", 0)),
                "n_nan": int(counts.get("NaN", 0)),
                "n_zero": int(counts.get("zero", 0)),
                "n_positive": int(counts.get("positive", 0)),
                "n_valid": n_valid,
                "median": numeric.median() if n_valid else np.nan,
                "q25": numeric.quantile(0.25) if n_valid else np.nan,
                "q75": numeric.quantile(0.75) if n_valid else np.nan,
                "min": numeric.min() if n_valid else np.nan,
                "max": numeric.max() if n_valid else np.nan,
                "n_cre": int(valid["is_cre"].astype(bool).sum()),
                "low_n": n_valid < cfg.low_n,
            })
    return pd.DataFrame(rows)


def median_matrix(summary, sources, targets):
    return (summary.pivot(index="source", columns="target", values="median")
            .reindex(index=[s.name for s in sources], columns=[t.name for t in targets]))
