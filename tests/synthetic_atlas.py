"""A tiny synthetic atlas for tests (no AllenSDK, no network).

Hierarchy (partition structures marked *):

    root 1
      brain 2
        A 10*            B 20             C 30*        D 40*
                       B1 21*  B2 22*                 D1 41 (finer than partition)
      fiber tracts 99* (excluded)

Also a minimal example of an atlas other than the Allen one.

Left (1) and right (2) records are derived from the combined ones (3): injections are on
the right except 1005 (left) and 1004 (70% right, 30% left); projections are split 25%
left / 75% right (mirrored for 1005). Experiment 1002 has no ipsilateral projection to D.
"""

import numpy as np
import pandas as pd

from tracer_connectivity.atlas.base import Atlas

STRUCTURES = [
    # id, acronym, name, path, in_partition
    (1, "root", "root", [1], False),
    (2, "brain", "Brain", [1, 2], False),
    (10, "A", "Area A", [1, 2, 10], True),
    (20, "B", "Area B", [1, 2, 20], False),
    (21, "B1", "Area B part 1", [1, 2, 20, 21], True),
    (22, "B2", "Area B part 2", [1, 2, 20, 22], True),
    (30, "C", "Area C", [1, 2, 30], True),
    (40, "D", "Area D", [1, 2, 40], True),
    (41, "D1", "Area D sublayer", [1, 2, 40, 41], False),
    (99, "fiber", "fiber tracts", [1, 99], True),
]
PARTITION = [10, 21, 22, 30, 40, 99]


class SyntheticAtlas(Atlas):
    name = "synthetic"
    description = "synthetic test atlas"
    excluded_structures = {99: "fiber tracts"}
    midline_um = None
    hemispheres = {1: "left", 2: "right"}

    def __init__(self, cfg, experiments=None, unionizes=None, seed=0):
        super().__init__(cfg)
        if experiments is None:
            experiments, unionizes = make_data(seed)
        self._experiments, self._unionizes = experiments, unionizes
        self._by_hemisphere = hemisphere_records(unionizes)

    def structures(self):
        df = pd.DataFrame([{"structure_id": s, "acronym": a, "name": n, "id_path": p,
                            "in_partition": part} for s, a, n, p, part in STRUCTURES])
        return df.set_index("structure_id", drop=False)

    def experiments(self):
        return self._experiments.copy()

    def unionizes(self, experiment_ids, structure_ids, log=None, on_progress=None,
                  should_stop=None, by_hemisphere=False):
        u = self._unionizes
        if by_hemisphere:
            u = pd.concat([u, self._by_hemisphere], ignore_index=True)
        u = u[u["experiment_id"].isin(experiment_ids) & u["structure_id"].isin(structure_ids)]
        failed = pd.DataFrame(columns=["experiment_id", "reason"])
        return u.reset_index(drop=True), failed


def make_data(seed=0):
    """Experiments injected in A, B1, B2, C with known injection fractions."""
    rng = np.random.default_rng(seed)
    exps, rows = [], []
    eid = 1000
    plans = [  # primary structure, injection fractions per partition structure
        (10, {10: 0.99, 21: 0.01}),
        (10, {10: 0.97, 30: 0.03}),
        (10, {10: 0.80, 30: 0.20}),            # below 0.95
        (21, {21: 0.96, 22: 0.04}),
        (21, {21: 1.00}),
        (22, {22: 0.98, 21: 0.02}),
        (22, {22: 0.60, 30: 0.40}),
        (30, {30: 0.50, 40: 0.50}),            # tie -> below threshold
        (30, {30: 0.40, 10: 0.60}),            # dominant A, primary C
        (10, {10: 1.00}),                      # target-defined (1010)
        (10, {10: 1.00}),                      # SypEGFP (1011)
    ]
    for primary, fractions in plans:
        eid += 1
        kind = {1010: "target-defined", 1011: "SypEGFP"}.get(eid, "standard")
        line = "Ai75" if kind == "target-defined" else ("Cre-X" if eid % 2 else None)
        exps.append({"experiment_id": eid, "primary_structure_id": primary,
                     "transgenic_line": line, "is_cre": line == "Cre-X",
                     "experiment_type": kind,
                     "injection_x": 5000.0, "injection_y": 3000.0, "injection_z": 7000.0,
                     "injection_volume": 0.1})
        for sid, f in fractions.items():
            rows.append({"experiment_id": eid, "structure_id": sid, "is_injection": True,
                         "hemisphere_id": 3, "normalized_projection_volume": f})
        for sid in PARTITION:
            value = float(rng.lognormal(-3, 1.5))
            rows.append({"experiment_id": eid, "structure_id": sid, "is_injection": False,
                         "hemisphere_id": 3, "normalized_projection_volume": value})
    unionizes = pd.DataFrame(rows)
    # special states: absent, NaN and zero projection records
    proj = ~unionizes["is_injection"]
    unionizes = unionizes[~(proj & (unionizes["experiment_id"] == 1001)
                            & (unionizes["structure_id"] == 30))]          # absent
    proj = ~unionizes["is_injection"]
    unionizes.loc[proj & (unionizes["experiment_id"] == 1002)
                  & (unionizes["structure_id"] == 21), "normalized_projection_volume"] = np.nan
    unionizes.loc[proj & (unionizes["experiment_id"] == 1004)
                  & (unionizes["structure_id"] == 10), "normalized_projection_volume"] = 0.0
    # parent records (the atlas also stores values for structures above the partition):
    # B (20) = B1 + B2, for injection and projection; NaN propagates, absent stays absent
    parents = []
    for (eid_, inj), group in unionizes.groupby(["experiment_id", "is_injection"]):
        members = group.set_index("structure_id")["normalized_projection_volume"]
        if inj and not ({21, 22} & set(members.index)):
            continue
        value = members.reindex([21, 22]).fillna(0.0).sum() if inj else \
            members.get(21, np.nan) + members.get(22, np.nan)
        parents.append({"experiment_id": eid_, "structure_id": 20, "is_injection": inj,
                        "hemisphere_id": 3, "normalized_projection_volume": value})
    unionizes = pd.concat([unionizes, pd.DataFrame(parents)], ignore_index=True)
    return pd.DataFrame(exps), unionizes.reset_index(drop=True)


LEFT_SHARE = {"injection": {1004: 0.3, 1005: 1.0}, "projection": {1005: 0.75}}


def hemisphere_records(unionizes):
    """Left and right records that add up to the combined ones."""
    frames = []
    for hemi in (1, 2):
        part = unionizes.copy()
        kind = np.where(part["is_injection"], "injection", "projection")
        default = np.where(part["is_injection"], 0.0, 0.25)
        left = np.array([LEFT_SHARE[k].get(e, d) for k, e, d in
                         zip(kind, part["experiment_id"], default)])
        part["normalized_projection_volume"] *= left if hemi == 1 else 1 - left
        part["hemisphere_id"] = hemi
        frames.append(part)
    left, right = frames
    for structure in (40,):            # 1002: everything in D is contralateral (left)
        rows = (~left["is_injection"] & (left["experiment_id"] == 1002)
                & (left["structure_id"] == structure))
        total = unionizes.loc[rows.to_numpy(), "normalized_projection_volume"].to_numpy()
        left.loc[rows, "normalized_projection_volume"] = total
        right.loc[rows, "normalized_projection_volume"] = 0.0
    both = pd.concat([left, right], ignore_index=True)
    # an injection share of 0 means no injection voxels: no record, as in the Allen data
    keep = ~(both["is_injection"] & (both["normalized_projection_volume"] == 0))
    return both[keep].reset_index(drop=True)
