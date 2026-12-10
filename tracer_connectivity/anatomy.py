"""Coronal atlas sections labelled by analysis unit, for figures 8 and 9."""

import numpy as np

PLANE_STEP_UM = 200


def coronal_units(atlas, ontology, units, log=lambda m: None):
    """Arrays saved as anatomy.npz. coronal_units[plane, dv, ml]: 0 outside the brain,
    k for units[k - 1], len(units) + 1 for tissue outside every unit."""
    labels, ap_um, ml_offset_um = atlas.coronal_planes(PLANE_STEP_UM, log)
    member_to_unit = {}
    for k, unit in enumerate(units, start=1):
        for member in unit.ids:
            member_to_unit[member] = k
    other = len(units) + 1

    ids = np.unique(labels)
    mapped = np.empty(len(ids), dtype=np.int16)
    for i, sid in enumerate(ids):
        if sid == 0:
            mapped[i] = 0
            continue
        unit = other
        if int(sid) in ontology:
            for ancestor in reversed(ontology.id_path(int(sid))):
                if ancestor in member_to_unit:
                    unit = member_to_unit[ancestor]
                    break
        mapped[i] = unit
    unit_planes = mapped[np.searchsorted(ids, labels)]
    midline = atlas.midline_um if atlas.midline_um is not None else np.nan
    return {
        "coronal_units": unit_planes,
        "coronal_ap_um": np.asarray(ap_um, float),
        "unit_names": np.array([u.name for u in units]),
        "voxel_um": np.array(float(atlas.cfg.resolution)),
        "ml_offset_um": np.array(float(ml_offset_um)),
        "midline_um": np.array(float(midline)),
    }
