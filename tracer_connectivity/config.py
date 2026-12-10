"""Folders and analysis parameters."""

import os
import sys
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path


def _data_dir():
    # TRACER_CONNECTIVITY_HOME, else the repository folder, else the working directory
    # (when the package is installed into site-packages). The standalone program keeps
    # its data next to the .exe, or in Documents if that folder is not writable.
    if os.environ.get("TRACER_CONNECTIVITY_HOME"):
        return Path(os.environ["TRACER_CONNECTIVITY_HOME"]).expanduser().resolve()
    if getattr(sys, "frozen", False):
        folder = Path(sys.executable).resolve().parent
        if os.access(folder, os.W_OK):
            return folder
        return Path.home() / "Documents" / "Tracer Connectivity"
    repo = Path(__file__).resolve().parent.parent
    return repo if (repo / "pyproject.toml").exists() else Path.cwd()


DATA_DIR = _data_dir()


@dataclass(frozen=True)
class Config:
    """Parameters of one run.

    qc_threshold      minimum fraction of an injection inside one source region
    max_target_spill  an experiment is used for a target only if its injection
                      fraction in that target is <= this value
    low_n             connections with fewer valid experiments are flagged
    include_target_defined
                      use target-defined experiments, which label only the source
                      neurons projecting to one chosen target (excluded by default)
    include_sypegfp   use SypEGFP experiments, which label synaptic terminals instead
                      of whole axons (excluded by default)
    ipsi_contra       also measure each projection in the injected (ipsilateral) and
                      the other (contralateral) hemisphere
    """
    qc_threshold: float = 0.95
    max_target_spill: float = 0.0
    low_n: int = 5
    include_target_defined: bool = False
    include_sypegfp: bool = False
    ipsi_contra: bool = False
    atlas: str = "allen_mouse"
    resolution: int = 25
    cache_dir: Path = None
    output_dir: Path = None

    def __post_init__(self):
        object.__setattr__(self, "cache_dir", Path(self.cache_dir or DATA_DIR / "allen_cache"))
        object.__setattr__(self, "output_dir", Path(self.output_dir or DATA_DIR / "output"))

    def excluded_types(self):
        """Experiment types left out of the analysis."""
        return tuple(t for t, used in (("target-defined", self.include_target_defined),
                                       ("SypEGFP", self.include_sypegfp)) if not used)

    def validate(self):
        if not 0 < self.qc_threshold <= 1:
            raise ValueError(f"QC threshold must be in (0, 1], got {self.qc_threshold}")
        if not 0 <= self.max_target_spill < 1:
            raise ValueError(f"Maximum injection in target must be in [0, 1), "
                             f"got {self.max_target_spill}")
        if self.low_n < 1:
            raise ValueError(f"Low-n flag must be at least 1, got {self.low_n}")
        return self

    def as_metadata(self):
        # folders are left out: they are machine-specific and would expose local paths
        return {k: v for k, v in asdict(self).items() if k not in ("cache_dir", "output_dir")}


@dataclass
class RunSpec:
    """Regions and parameters of a run, as saved in run_parameters.json ("spec")
    and in settings files."""
    sources: list
    targets: list = None
    name: str = ""
    qc_threshold: float = 0.95
    region_thresholds: dict = field(default_factory=dict)
    max_target_spill: float = 0.0
    low_n: int = 5
    include_target_defined: bool = False
    include_sypegfp: bool = False
    ipsi_contra: bool = False

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        data = data.get("spec", data)       # accepts a run_parameters.json too
        if not data.get("sources"):
            raise ValueError("Settings file has no source regions")
        spec = cls(**{k: data[k] for k in cls.__dataclass_fields__ if k in data})
        # files written before these options existed used all experiment types
        for option in ("include_target_defined", "include_sypegfp"):
            if option not in data:
                setattr(spec, option, True)
        return spec

    def config(self, base=None):
        return replace(base or Config(), qc_threshold=float(self.qc_threshold),
                       max_target_spill=float(self.max_target_spill), low_n=int(self.low_n),
                       include_target_defined=bool(self.include_target_defined),
                       include_sypegfp=bool(self.include_sypegfp),
                       ipsi_contra=bool(self.ipsi_contra)).validate()

    def default_name(self):
        specs = list(self.sources) + list(self.targets or [])
        return "_".join(s.split("=")[0] for s in specs)[:60]


def check_run_name(name):
    """Run names are folder names, so characters not allowed on Windows are refused."""
    name = (name or "").strip()
    if not name:
        raise ValueError("Run name is empty")
    bad = sorted(set(name) & set('\\/:*?"<>|'))
    if bad:
        raise ValueError(f"Run name cannot contain {' '.join(bad)}")
    return name
