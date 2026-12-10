"""Allen Mouse Brain Connectivity Atlas through AllenSDK.

Injection QC and ranking use the 316 summary structures (structure set 167587189).
The main analysis uses both hemispheres combined (hemisphere_id 3); the optional
ipsi/contra analysis also left (1) and right (2). Fiber tracts are
excluded. Data are cached by AllenSDK in cfg.cache_dir and downloaded only once.
"""

import numpy as np
import pandas as pd

from .base import Atlas, Cancelled

SUMMARY_STRUCTURE_SET_ID = 167587189
BOTH_HEMISPHERES = 3

# Allen products in the connectivity catalogue. Target-defined experiments use Ai75
# reporter mice with retrograde CAV2-Cre in a target region, so they label only the
# source neurons projecting to that target. SypEGFP labels synaptic terminals.
EXPERIMENT_TYPES = {
    5: "standard",          # Mouse Connectivity Projection
    35: "standard",         # anterograde Cre-defined EGFP
    45: "standard",         # projection mapping for cell type characterization
    36: "SypEGFP",          # anterograde Cre-defined SypEGFP
    42: "target-defined",   # target-defined anterograde projectome (visual areas)
    44: "target-defined",   # target-defined anterograde projectome (associational cortex)
    31: "retina",           # retina projection
}


class AllenMouseAtlas(Atlas):
    name = "allen_mouse"
    description = ("Allen Mouse Brain Connectivity Atlas (CCFv3, 25 um); "
                   "normalized_projection_volume, both hemispheres combined")
    excluded_structures = {1009: "fiber tracts"}
    seconds_per_download = 4
    midline_um = 5700.0
    hemispheres = {1: "left", 2: "right"}

    def __init__(self, cfg):
        super().__init__(cfg)
        self._mcc = None

    @property
    def mcc(self):
        if self._mcc is None:
            from allensdk.core.mouse_connectivity_cache import MouseConnectivityCache
            self.cfg.cache_dir.mkdir(parents=True, exist_ok=True)
            self._mcc = MouseConnectivityCache(
                resolution=self.cfg.resolution, cache=True,
                manifest_file=str(self.cfg.cache_dir / "manifest.json"))
        return self._mcc

    def structures(self):
        nodes = self.mcc.get_structure_tree().nodes()
        df = pd.DataFrame([{
            "structure_id": int(n["id"]),
            "acronym": n["acronym"],
            "name": n["name"],
            "id_path": [int(x) for x in n["structure_id_path"]],
            "in_partition": SUMMARY_STRUCTURE_SET_ID in (n.get("structure_set_ids") or []),
        } for n in nodes])
        return df.set_index("structure_id", drop=False)

    def experiments(self):
        catalogue = self.mcc.get_experiments(dataframe=True, cre=None).reset_index(drop=True)
        catalogue["experiment_id"] = catalogue["id"].astype(int)
        catalogue["primary_structure_id"] = catalogue["structure_id"].astype(int)
        catalogue["experiment_type"] = catalogue["product_id"].map(EXPERIMENT_TYPES).fillna("other")
        # Cre driver lines all have "Cre" in their name; Ai75 is a Cre reporter line
        line = catalogue["transgenic_line"].fillna("").astype(str)
        catalogue["is_cre"] = line.str.contains("Cre")
        return catalogue

    def missing_from_cache(self, experiment_ids):
        return [int(e) for e in experiment_ids
                if not (self.cfg.cache_dir / f"experiment_{int(e)}"
                        / "structure_unionizes.csv").exists()]

    def unionizes(self, experiment_ids, structure_ids, log=None, on_progress=None,
                  should_stop=None, by_hemisphere=False):
        hemisphere_ids = [BOTH_HEMISPHERES] + (list(self.hemispheres) if by_hemisphere else [])
        frames, failed = [], []
        total = len(experiment_ids)
        to_download = set(self.missing_from_cache(experiment_ids))
        if log and to_download:
            log(f"{len(to_download)} of {total} experiments are not cached and will be "
                "downloaded from the Allen API.")
        downloaded = 0
        for done, eid in enumerate(experiment_ids, start=1):
            if should_stop and should_stop():
                raise Cancelled(f"Cancelled after {done - 1} of {total} experiments "
                                f"({downloaded} downloaded and kept in the cache).")
            if log and (done == 1 or done % 25 == 0 or done == total):
                log(f"Loading experiment data: {done} of {total}")
            try:
                df = self.mcc.get_experiment_structure_unionizes(
                    experiment_id=int(eid), is_injection=None,
                    structure_ids=list(structure_ids), include_descendants=False,
                    hemisphere_ids=hemisphere_ids)
            except Exception as error:      # reported to the user; the run then stops
                failed.append({"experiment_id": int(eid), "reason": repr(error)})
                continue
            if df is None or df.empty:
                failed.append({"experiment_id": int(eid), "reason": "no unionize records"})
                continue
            frames.append(df.assign(experiment_id=int(eid)))
            if int(eid) in to_download:
                downloaded += 1
            if on_progress:
                on_progress(done, total, downloaded, len(to_download))

        failed = pd.DataFrame(failed, columns=["experiment_id", "reason"])
        if not frames:
            return pd.DataFrame(), failed
        unionizes = pd.concat(frames, ignore_index=True)
        unionizes["is_injection"] = (unionizes["is_injection"].astype(str).str.lower()
                                     .isin(["true", "1"]))
        for col in ("structure_id", "hemisphere_id"):
            unionizes[col] = unionizes[col].astype(int)
        key = ["experiment_id", "structure_id", "hemisphere_id", "is_injection"]
        if unionizes.duplicated(key).any():
            raise ValueError(f"{int(unionizes.duplicated(key).sum())} duplicate unionize records")
        return unionizes, failed

    def _planes_file(self):
        return self.cfg.cache_dir / "anatomy" / "coronal_labels.npz"

    def coronal_ready(self):
        return self._planes_file().exists()

    def coronal_planes(self, step_um, log=None):
        # Cut once from the CCFv3 annotation (x = AP, y = DV, z = ML) and cached.
        path = self._planes_file()
        if path.exists():
            with np.load(path) as stored:
                return stored["labels"], stored["ap_um"], float(stored["ml_offset_um"])
        if log:
            log("Downloading the Allen annotation volume (once)")
        annotation = np.asarray(self.mcc.get_annotation_volume()[0])
        res = float(self.cfg.resolution)
        step = max(1, int(round(step_um / res)))
        index = np.arange(step // 2, annotation.shape[0], step)
        mid = annotation.shape[2] // 2
        labels = annotation[index, :, mid:].astype(np.uint32)
        ap_um = index * res + res / 2
        ml_offset_um = mid * res
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, labels=labels, ap_um=ap_um, ml_offset_um=np.array(ml_offset_um))
        return labels, ap_um, ml_offset_um

    def data_files(self, experiment_ids):
        base = self.cfg.cache_dir
        files = [base / "experiments.json", base / "structures.json"]
        files += [base / f"experiment_{int(e)}" / "structure_unionizes.csv"
                  for e in sorted(experiment_ids)]
        if self.coronal_ready():
            files.append(self._planes_file())
        return files

    def provenance(self):
        try:
            from allensdk import __version__ as sdk_version
        except ImportError:
            sdk_version = None
        return {**self.describe(), "source": "Allen Mouse Brain Connectivity Atlas",
                "api": "http://api.brain-map.org", "allensdk": sdk_version,
                "reference_space": "annotation/ccf_2017", "resolution_um": self.cfg.resolution}

    def describe(self):
        return {**super().describe(), "partition_structure_set": SUMMARY_STRUCTURE_SET_ID,
                "hemisphere_ids": [BOTH_HEMISPHERES]}
