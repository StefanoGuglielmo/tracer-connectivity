# Tracer Connectivity

Measures anatomical connectivity between any brain regions you choose, using the
anterograde tracer experiments of the
[Allen Mouse Brain Connectivity Atlas](https://connectivity.brain-map.org/).
For each source → target connection it reports injection quality control, projection
strength and the rank of the target among all brain regions, with tables, a summary
report and publication-ready figures. It can be used from a desktop application or from
the command line.

![Selecting entorhinal and hippocampal regions, running the analysis and browsing the
results](docs/images/demo.gif)

*A complete run in the desktop application (light theme): lateral and medial entorhinal
cortex (ENTl, ENTm), dentate gyrus (DG), CA3 and CA1 as sources and targets, with the
ipsilateral/contralateral option (data already in the local cache), then the figures and
a preview of another colour map in the Customize panel.*

## Installation

Requires [Anaconda or Miniconda](https://docs.conda.io/). AllenSDK 2.16.2 needs Python 3.10.

```
git clone https://github.com/StefanoGuglielmo/tracer-connectivity.git
cd tracer-connectivity
conda env create -f environment.yml
conda activate allen_connectivity
python -m pytest            # optional check, about 30 s, no internet needed
```

`environment.yml` installs the package in editable mode with AllenSDK and the GUI.
`environment-lock-win64.yml` is the exact Windows environment the results were validated
with.

> [!IMPORTANT]
> **The first run with new regions takes longer.** The repository contains no Allen
> data: the first time you analyse a region, its experiments are downloaded from the
> Allen Institute (about 4 s per experiment, internet needed). A large set of regions
> can take several minutes; the five regions of the example below (185 experiments)
> take about 10 minutes. The data are kept in `allen_cache/`, so every later run with
> those regions starts in seconds, without internet. The desktop application shows how
> many experiments still have to be downloaded before you start, and asks before
> downloading; a run can be cancelled at any time without losing what was downloaded.
> The first run with coronal figures also downloads the atlas annotation once.

Results go to `output/`. `allen_cache/` and `output/` are created in the repository
folder; set `TRACER_CONNECTIVITY_HOME` to keep them elsewhere.

## Standalone Windows program

No Python needed: download `TracerConnectivity-<version>-windows-x64.zip` (about 300 MB)
from the [Releases page](https://github.com/StefanoGuglielmo/tracer-connectivity/releases),
unzip it anywhere (for example in Documents) and run `TracerConnectivity.exe` in the
unzipped folder. It is the desktop application described below, with the same package
versions as `environment-lock-win64.yml`.

- `allen_cache` and `output` are created next to `TracerConnectivity.exe`; if that
  folder is not writable, in `Documents\Tracer Connectivity`. The first run with new
  regions downloads their data, as explained above.
- The program is not signed, so Windows may show "Windows protected your PC" the first
  time: choose *More info* and then *Run anyway*.
- The command-line tools are available only in the Python installation.

To build it yourself, run `packaging\build_exe.bat` from the Anaconda Prompt with the
environment active (the program is written to `dist\TracerConnectivity`). On GitHub,
the `windows-exe` workflow builds it on Windows and attaches the zip to the release each
time a version tag such as `v2.5.0` is pushed.

## Desktop application

```
python run_gui.py            # or double-click start_gui.bat on Windows
```

The navigation bar on the far left switches between *Setup* (shows or hides the setup
column), *Summary*, *Figures*, *Tables* and *Log*; *Open run*, *Settings* and *Help* sit
at its bottom. The setup column follows three numbered steps:

1. **Regions.** Browse or search the atlas tree; the number next to each region is how
   many experiments have their primary injection there. Add regions as sources
   (double-click or *Add to sources*); they appear as chips. Switch off *Targets =
   sources* to choose different targets. To combine regions into one, select their
   chips and press *Group…*.
2. **Analysis.** Set the injection QC threshold, choose whether to include target-defined
   and SypEGFP experiments (see Methods) and whether to add the ipsilateral/contralateral
   analysis. *Advanced settings* holds the low-n flag, the maximum injection allowed in
   a target and the output folder.
3. **Run.** This card reports overlapping or invalid choices and how many experiments
   still have to be downloaded (first run only, see above). Press **Run analysis**
   (Ctrl+R); progress and *Cancel* appear here. If no experiment of a source region
   reaches the threshold, the program shows that region's injection fractions and lets
   you set a threshold for that region only.

After a run, the run name and its key numbers (regions, accepted experiments,
connections, QC threshold) stay above the results. *Figures* shows thumbnails on the left
and the selected figure on a neutral canvas (wheel to zoom, double-click to fit); *Options*
opens the figure settings, and *Redraw figures* does not reload data. *Open run*
(Ctrl+O) reopens an earlier run with its settings; *Settings* loads or saves a set of
regions and parameters. *Settings > Appearance* switches between a light and a dark
theme, or follows the Windows setting (Ctrl+Shift+L switches directly); figures keep
their white background in both. The interface uses the Inter and JetBrains Mono fonts,
included with the program under the SIL Open Font License
(`tracer_connectivity/gui/assets/fonts`).

*Customize* (next to *Options*) changes how the figures look, never what they show:

- *All figures*: colours (accepted, rejected, contralateral, text, axes, grid), the colour
  map of the matrices, network and projection map (perceptually uniform maps only), font
  and font sizes, axis and tick lines, marker size, values in matrix cells.
- *This figure*: title, axis labels, axis limits, tick spacing, rotation of the x labels,
  legend position and figure size. The fields show the figure's own values; change one to
  set it. These apply to the same figure in every region set.

Each change is previewed at once; *Apply to all figures* saves them (PNG, SVG, PDF).
Values, the log/linear scale, injection QC and sample sizes are not affected. When axis
limits hide data points, the panel says how many. The settings are saved with the figures
(`figures/figure_style.json`), so *Open run* and *Redraw figures* give the same figures
again; *Save style…* and *Load style…* reuse a style in other runs, and *Restore default
style* goes back to the predefined one.

| Summary of a run (light theme) | Figures with the Customize panel (dark theme) |
|---|---|
| ![Summary tab](docs/images/gui_summary.png) | ![Figures tab](docs/images/gui_figures.png) |

## Example: entorhinal-hippocampal circuit

```
python run_analysis.py --sources ENTl ENTm DG CA3 CA1 --ipsi-contra --figures --name hippocampal_circuit
python make_figures.py --name hippocampal_circuit --per-region
```

The first time, this downloads 185 experiments (about 10 minutes); afterwards it runs
in seconds. Default settings: QC threshold 0.95, wild type and Cre-line experiments
together. Accepted experiments: ENTl 11 of 42, ENTm 11 of 38, DG 14 of 43, CA3 10 of 29,
CA1 8 of 33.

| Median strength matrix (Fig4) | Ipsilateral and contralateral matrices (Fig12) |
|---|---|
| ![Fig4](docs/images/fig_matrix.png) | ![Fig12](docs/images/fig_ipsi_contra_matrix.png) |

| Network of median projections (Fig6) | Strength and rank of each connection (Fig10) |
|---|---|
| ![Fig6](docs/images/fig_network.png) | ![Fig10](docs/images/fig_connection_summary.png) |

The strongest connections follow the classical circuit: CA3 → CA1 (median 14.5, the
first target of CA3 among 315 regions), DG → CA3 (1.7, first target of DG), and the
entorhinal projections to DG and CA1 (ENTm → DG 1.7, ENTl → CA1 1.1). Values above 1 are
possible because the projection volume is divided by the injection volume.

| Injection sites (Fig8) | Median projection on coronal sections (Fig9) |
|---|---|
| ![Fig8](docs/images/fig_injections_coronal.png) | ![Fig9](docs/images/fig_projection_map.png) |

| Ipsi vs contra, from DG (Fig13) | Ipsi vs contra, from CA3 (Fig13) |
|---|---|
| ![Fig13 DG](docs/images/fig_ipsi_contra_DG.png) | ![Fig13 CA3](docs/images/fig_ipsi_contra_CA3.png) |

DG → CA3 stays in the injected hemisphere (median laterality index -0.99), whereas CA3
also projects strongly to the other side: to the contralateral CA3 (median 1.35) and to
the contralateral CA1 (4.1; laterality index -0.46).

## Command line

```
python run_analysis.py --list-regions retrosplenial       # acronyms and experiment counts
python run_analysis.py --sources ENT RSP --figures
python run_analysis.py --sources RSPv RSPd --targets ENTl ENTm "HPFsub=CA1+SUB" --name my_run
python run_analysis.py --sources CLA SUB --region-threshold CLA=0.5
python run_analysis.py --spec output/my_run/run_parameters.json --name my_run_repeat
python run_analysis.py --verify output/my_run     # results and cache match the manifest
python make_figures.py --name my_run --scale linear --per-region
python make_figures.py --name my_run --figure-style my_figure_style.json
```

See `--help` of each script for all options.

## Regions

A region is an Allen acronym or structure id (`RSPv`, `886`), or a named group of
structures (`PHR=ENT+POR`) whose values are summed. Regions must be at or above the
**analysis level**, the 316 Allen summary structures on which injection QC and ranking are
computed (a finer structure such as `CA1sp` is rejected with the parent to use), and they
must not overlap. Fiber tracts are excluded from the analysis. Targets default to the
sources.

## Methods

- **Experiments**: wild type and Cre driver lines whose primary injection lies in a source
  region; the line and the experiment type are kept in every table. *Target-defined*
  experiments (Ai75 reporter mice with retrograde CAV2-Cre injected in a target region)
  label only the source neurons that project to that target, so they do not represent the
  whole output of the source. *SypEGFP* experiments label synaptic terminals instead of
  whole axons, so their values measure something slightly different. Both types are
  excluded by default; include either or both with the checkboxes in the GUI or with
  `--include-target-defined` and `--include-sypegfp`.
- **Injection QC**: the dominant injection region across the whole brain must be a source
  region holding at least the QC threshold (default 0.95) of the injection. For each
  connection, experiments with any injection in the target are not used.
- **Strength**: Allen `normalized_projection_volume`, both hemispheres, summarised as
  median and IQR per connection without further normalisation.
- **Rank**: position of the target among all summary structures, with the selected regions
  as single units and the source removed; only positive values are ranked. Ranks depend on
  the selected regions and are comparable only within one run.
- **Missing values**: absent records, NaN and zero are kept apart and counted; nothing is
  converted to zero.
- **Low n**: connections with fewer than 5 valid experiments are flagged as exploratory.
- **Ipsilateral / contralateral** (optional; GUI checkbox or `--ipsi-contra`): the same
  experiments and connections, measured in the injected hemisphere and in the other one
  (Allen left and right values, which add up to the combined value). The injected
  hemisphere is the one holding most of the injection; no experiment is excluded on this,
  and the share of each injection in its hemisphere is reported. Per experiment: the
  contra/ipsi ratio (undefined when ipsi is 0) and the laterality index
  (contra - ipsi)/(contra + ipsi), from -1 (ipsilateral only) to +1 (contralateral only);
  medians per connection. When a region projects to itself only the contralateral value is
  used, because the ipsilateral one is the injection site.

Anterograde labelling is not functional connectivity, and A → B and B → A are measured
with different experiments.

## Outputs

Each run is saved in `output/<run name>/`:

| File | Content |
|---|---|
| `summary.html` | parameters, QC per region, connections sorted by strength, warnings |
| `experiment_qc.csv` | every experiment: type, mouse line, injection fractions, QC decision |
| `pair_qc.csv` | experiment × target: used, or excluded for injection in the target |
| `cohort_sizes.csv`, `rejections.csv` | experiments per connection; QC decisions per region |
| `strength_*.csv`, `rank_*.csv` | per experiment and per connection; median strength matrix |
| `target_profile.csv` | brain-wide targets of each source |
| `ipsi_contra_*.csv`, `*_median_matrix.csv` | ipsi/contra option: injected side, values, medians |
| `run_parameters.json` | regions, parameters and software version (`--spec` repeats the run) |
| `run_manifest.json` | provenance: versions, git commit, input files and results with checksums |
| `run_log.txt`, `anatomy.npz` | run log; atlas sections for figures 8-9 |
| `figures/` | PNG (300 dpi), SVG and PDF; `figure_style.json` if the figures were customized |

Figures: 1 injection QC · 2 strength per experiment · 3 A → B next to B → A ·
4 median strength matrix · 5 rank · 6 network · 7 brain-wide target profile ·
8 injection sites on coronal sections · 9 projection map on coronal sections ·
10 connection summary (size = strength, colour = rank) · 11 strongest connections ·
12 ipsilateral and contralateral matrices · 13 ipsi vs contra per experiment and laterality
index (12 and 13 only with the ipsi/contra option).
With the per-region option, each source region also gets its own set. In the figures,
wild-type and Cre-line experiments are drawn together (circles) and target-defined
experiments as triangles; the figure option *Cre lines and wild type apart*
(`--split-lines`) draws Cre lines as filled and wild type as open circles. The analysis
always uses both together.

## Project layout

```
tracer_connectivity/
  atlas/           atlas access; allen_mouse.py holds all AllenSDK code
  ontology.py      structure hierarchy
  regions.py       region parsing and validation
  measurements.py  experiment × region values shared by the analyses
  qc.py, strength.py, rank.py, profile.py, ipsi_contra.py
  anatomy.py       coronal sections for figures 8-9
  pipeline.py      load → analyse → save, used by the CLI and the GUI
  report.py        summary.html
  provenance.py    run_manifest.json
  figures/, gui/, cli.py
tests/             tests on a small synthetic atlas
packaging/         recipe and script for the standalone Windows program
docs/images/       screenshots and example figures for this README
tools/compare_runs.py   compares the tables of two runs
```

## Testing

`python -m pytest` runs the tests on a synthetic atlas. To compare against saved runs
with the real data, set `TC_REFERENCE_DIR` to a folder of reference runs before running
pytest; each run is repeated from its `run_parameters.json` and every table is compared.
`python tools/compare_runs.py RUN_A RUN_B` compares two runs directly.

## Citing

If you use Tracer Connectivity in your research, please cite the specific version used:

Guglielmo, S. (2026). *Tracer Connectivity* (Version 2.5.0) [Computer software]. GitHub.
https://github.com/StefanoGuglielmo/tracer-connectivity

```bibtex
@software{guglielmo_tracer_connectivity,
  author  = {Guglielmo, Stefano},
  title   = {Tracer Connectivity},
  version = {2.5.0},
  year    = {2026},
  url     = {https://github.com/StefanoGuglielmo/tracer-connectivity}
}
```

## Data and citation

The repository contains no Allen data; they are downloaded through AllenSDK when the
program runs; the example figures in `docs/images` are derived from them. The Allen
Mouse Brain Connectivity Atlas is © Allen Institute for Brain Science, free for
noncommercial use under the Allen Institute's
[terms of use](https://alleninstitute.org/terms-of-use/). Results should cite the
dataset as described in the Allen Institute
[citation policy](https://alleninstitute.org/citation-policy/), and:

- Oh SW et al. (2014). A mesoscale connectome of the mouse brain. *Nature* 508, 207-214.
  https://doi.org/10.1038/nature13186
- Wang Q et al. (2020). The Allen Mouse Brain Common Coordinate Framework: a 3D reference
  atlas. *Cell* 181, 936-953. https://doi.org/10.1016/j.cell.2020.04.007

## License

The code is released under the MIT License (see `LICENSE`). The license covers this
software only, not the Allen data it downloads, which remain under the Allen Institute's
terms of use.
