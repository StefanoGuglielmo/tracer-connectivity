"""Interface between the analysis and an atlas.

An atlas provides plain tables:

structures()   index structure_id; columns acronym, name, id_path (root ... structure),
               in_partition (True for the non-overlapping structures used for injection
               QC and ranking; for the Allen atlas, the summary structures)
experiments()  experiment_id, primary_structure_id, transgenic_line (empty = wild type),
               is_cre (Cre driver line), experiment_type ("standard", or a type such as
               "target-defined"), injection_x/y/z (um), injection_volume
unionizes()    experiment_id, structure_id, hemisphere_id, is_injection, and
               `value_column`. Injection records hold the fraction of the injection in
               the structure, projection records the projection strength. Missing
               records stay missing. By default both hemispheres combined; with
               `by_hemisphere`, also the records of each hemisphere in `hemispheres`.
"""


class Cancelled(RuntimeError):
    """The user cancelled a long operation."""


class Atlas:
    name = "base"
    description = ""
    value_column = "normalized_projection_volume"
    value_label = "Normalized projection volume"
    excluded_structures = {}        # id -> name, removed from the whole analysis
    seconds_per_download = 0.0
    midline_um = None               # used to mirror injections in the coronal figures
    hemispheres = None              # {hemisphere_id: "left"/"right"} if unionizes() can
                                    # return each hemisphere separately

    def __init__(self, cfg):
        self.cfg = cfg

    def structures(self):
        raise NotImplementedError

    def experiments(self):
        raise NotImplementedError

    def unionizes(self, experiment_ids, structure_ids, log=None, on_progress=None,
                  should_stop=None, by_hemisphere=False):
        """Return (unionizes, failed), failed having columns experiment_id, reason."""
        raise NotImplementedError

    def missing_from_cache(self, experiment_ids):
        return []

    def coronal_ready(self):
        return False

    def coronal_planes(self, step_um, log=None):
        """Return (labels[plane, dv, ml], ap_um[plane], ml_offset_um), right hemisphere."""
        raise NotImplementedError

    def data_files(self, experiment_ids):
        """Cached input files of these experiments, for the run manifest."""
        return []

    def provenance(self):
        """Release and source of the atlas data, for the run manifest."""
        return self.describe()

    def describe(self):
        return {"atlas": self.name, "description": self.description,
                "value": self.value_column,
                "excluded_structures": list(self.excluded_structures.values())}
