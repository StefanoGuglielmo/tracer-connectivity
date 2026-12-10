"""Experiment x region measurements shared by strength, rank and target profile.

Each projection value has a state:
  absent    no record for the region (or for any member of a group)
  NaN       record present, value missing
  zero      record present, value 0
  positive  record present, value > 0
Absent and NaN values are never treated as zero.

An absent *injection* record means the structure contains no injection voxels, so
it is read as an injection fraction of 0.
"""

import numpy as np
import pandas as pd

ABSENT, NAN, ZERO, POSITIVE = 0, 1, 2, 3
STATE_NAMES = np.array(["absent", "NaN", "zero", "positive"], dtype=object)


def injection_matrix(unionizes, experiment_ids, value_column):
    """Experiments x structures injection fractions (absent = 0), and whether each
    experiment has any injection record."""
    inj = unionizes[unionizes["is_injection"]]
    matrix = inj.pivot(index="experiment_id", columns="structure_id", values=value_column)
    has_records = pd.Series(True, index=matrix.index)
    matrix = matrix.reindex(experiment_ids).fillna(0.0)
    has_records = has_records.reindex(experiment_ids).fillna(False).astype(bool)
    return matrix, has_records


def region_fraction(matrix, region):
    cols = [sid for sid in region.ids if sid in matrix.columns]
    return matrix[cols].sum(axis=1) if cols else pd.Series(0.0, index=matrix.index)


class UnitTable:
    """Projection values (float, NaN unless zero/positive) and state codes for
    every experiment x unit."""

    def __init__(self, experiment_ids, units, values, states):
        self.units = list(units)
        self.values = values
        self.states = states
        self.row = {int(e): i for i, e in enumerate(experiment_ids)}
        self.col = {u.name: j for j, u in enumerate(self.units)}

    def get(self, experiment_id, unit_name):
        i, j = self.row[int(experiment_id)], self.col[unit_name]
        return self.values[i, j], STATE_NAMES[self.states[i, j]]


def unit_table(unionizes, experiment_ids, units, value_column):
    proj = unionizes.loc[~unionizes["is_injection"],
                         ["experiment_id", "structure_id", value_column]]
    member_ids = sorted({sid for u in units for sid in u.ids})
    proj = proj[proj["structure_id"].isin(member_ids)]
    values = proj.pivot(index="experiment_id", columns="structure_id", values=value_column)
    present = proj.assign(_p=True).pivot(index="experiment_id", columns="structure_id",
                                         values="_p")
    val = values.reindex(index=experiment_ids, columns=member_ids).to_numpy(float)
    pres = (present.reindex(index=experiment_ids, columns=member_ids)
            .fillna(False).to_numpy(bool))
    col_of = {sid: k for k, sid in enumerate(member_ids)}

    out_values = np.full((len(experiment_ids), len(units)), np.nan)
    out_states = np.empty((len(experiment_ids), len(units)), dtype=np.int8)
    for j, unit in enumerate(units):
        cols = [col_of[sid] for sid in unit.ids]
        absent = ~pres[:, cols].all(axis=1)
        is_nan = ~absent & np.isnan(val[:, cols]).any(axis=1)
        total = np.zeros(len(experiment_ids))
        for c in cols:          # member by member, in Region.ids order
            total = total + val[:, c]
        ok = ~absent & ~is_nan
        out_values[ok, j] = total[ok]
        out_states[:, j] = np.select([absent, is_nan, total == 0], [ABSENT, NAN, ZERO],
                                     POSITIVE)
    return UnitTable(experiment_ids, units, out_values, out_states)
