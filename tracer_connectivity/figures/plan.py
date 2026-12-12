"""List of figures, drawing and saving."""

import json
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

from .coronal import figure_injection_coronal, figure_projection_map
from .lateral import figure_ipsi_contra, figure_ipsi_contra_matrices
from .matrices import figure_connection_summary, figure_matrix
from .network import figure_network
from .rankings import figure_target_profile, figure_top_connections
from .strips import figure_qc, figure_rank, figure_reciprocal, figure_strength
from .customize import (STYLE_FILE, apply_overrides, figure_settings, is_default, save_style,
                        style_context)
from .style import figure_options, plt, save

DEFAULT_OPTIONS = {"scale": "log", "self": False, "top": 25, "min_n": 1, "layout": "spring",
                   "network_top": 0, "top_connections": 30, "split_lines": False}
ALL_REGIONS = "All regions"


def load_run(run_dir):
    run_dir = Path(run_dir)
    if not (run_dir / "run_parameters.json").exists():
        raise FileNotFoundError(f"No run found in {run_dir} (run_parameters.json missing)")
    tables = {p.stem: pd.read_csv(p) for p in run_dir.glob("*.csv")}
    with open(run_dir / "run_parameters.json", encoding="utf-8") as handle:
        tables["metadata"] = json.load(handle)
    if (run_dir / "anatomy.npz").exists():
        with np.load(run_dir / "anatomy.npz") as arrays:
            tables["anatomy"] = {k: arrays[k] for k in arrays.files}
    return tables


def figure_plan(options, only=None):
    """(label, file stem, function) for each figure. With `only`, figures show that
    source region and the matrices (Fig4, Fig10) are left out."""
    options = {**DEFAULT_OPTIONS, **options}
    scale, with_self = options["scale"], options["self"]
    tag = "_with_self" if with_self else ""
    plan = [
        ("Fig1  Injection QC", "Fig1_injection_QC",
         lambda t: figure_qc(t, only=only)),
        ("Fig2  Strength per experiment", f"Fig2_strength_{scale}{tag}",
         lambda t: figure_strength(t, scale, with_self, only=only)),
        ("Fig3  A→B and B→A", f"Fig3_reciprocal_{scale}",
         lambda t: figure_reciprocal(t, scale, only=only)),
        ("Fig4  Connectivity matrix", f"Fig4_matrix_{scale}",
         lambda t: figure_matrix(t, scale)),
        ("Fig5  Rank", f"Fig5_rank{tag}",
         lambda t: figure_rank(t, with_self, only=only)),
        ("Fig6  Network", f"Fig6_network_{options['layout']}",
         lambda t: figure_network(t, scale, options["min_n"], options["layout"], only=only,
                                  top_edges=options["network_top"])),
        ("Fig7  Brain-wide target profile", "Fig7_target_profile",
         lambda t: figure_target_profile(t, options["top"], only=only)),
        ("Fig8  Injection sites (coronal)", "Fig8_injection_coronal",
         lambda t: figure_injection_coronal(t, only=only)),
        ("Fig9  Projection map (coronal)", "Fig9_projection_map",
         lambda t: figure_projection_map(t, scale=scale, only=only)),
        ("Fig10  Connection summary", f"Fig10_connection_summary_{scale}",
         lambda t: figure_connection_summary(t, scale)),
        ("Fig11  Strongest connections", "Fig11_strongest_connections",
         lambda t: figure_top_connections(t, options["top_connections"], only=only)),
        ("Fig12  Ipsi/contra matrices", f"Fig12_ipsi_contra_matrix_{scale}",
         lambda t: figure_ipsi_contra_matrices(t, scale)),
        ("Fig13  Ipsi vs contra", f"Fig13_ipsi_contra_{scale}",
         lambda t: figure_ipsi_contra(t, scale, only=only)),
    ]
    if only:   # matrix-type figures summarise all regions together
        plan = [p for p in plan if not p[1].startswith(("Fig4_", "Fig10_", "Fig12_"))]
    return plan


def _plan(tables, options, only):
    plan = figure_plan(options, only)
    if "ipsi_contra_cells" not in tables:        # run made without the ipsi/contra option
        plan = [p for p in plan if not p[1].startswith(("Fig12_", "Fig13_"))]
    return plan


def render(tables, options, out_dir, only=None, log=print, should_stop=lambda: False,
           on_figure=None):
    """Draw and save the figures; one that cannot be drawn is logged and skipped.
    on_figure() is called after each figure (for progress)."""
    files = []
    where = f" ({only})" if only else ""
    plan = _plan(tables, options, only)
    style = options.get("style")
    for label, stem, make in plan:
        if should_stop():
            break
        fig = None
        try:
            with style_context(style), figure_options(options):
                fig = make(tables)
                if fig is None:
                    log(f"{label}{where}: skipped (no connection measured in both "
                        f"directions)")
                    continue
                number = stem.split("_")[0]
                for warning in apply_overrides(fig, figure_settings(style, number), style):
                    log(f"{label}{where}: {warning}")
                save(fig, out_dir, stem)
            files.append((label, Path(out_dir) / f"{stem}.png"))
        except ValueError as error:          # expected: nothing to draw
            log(f"{label}{where}: skipped ({error})")
        except Exception:                    # unexpected: report, keep going
            log(f"{label}{where}: FAILED\n{traceback.format_exc()}")
        finally:
            if fig is not None:
                plt.close(fig)
            if on_figure:
                on_figure()
    return files


def regions_with_data(tables):
    qc = tables["experiment_qc"]
    accepted = qc[qc["accepted"].astype(str).str.lower() == "true"]
    return [s for s in tables["metadata"]["sources"] if (accepted["source"] == s).any()]


def render_all(tables, options, out_dir, per_region=False, log=print,
               should_stop=lambda: False, on_progress=None):
    """All-region set, plus one set per source region with accepted experiments."""
    out_dir = Path(out_dir)
    regions = []
    if per_region:
        with_data = set(regions_with_data(tables))
        for region in tables["metadata"]["sources"]:
            if region in with_data:
                regions.append(region)
            else:
                log(f"{region}: no accepted experiment, no per-region figures")
    total = len(_plan(tables, options, None)) + sum(
        len(_plan(tables, options, region)) for region in regions)
    done = [0]

    def step():
        done[0] += 1
        if on_progress:
            on_progress(min(done[0], total), total)

    if on_progress:
        on_progress(0, total)
    style_file = out_dir / STYLE_FILE        # the style travels with the figures it made
    if is_default(options.get("style")):
        style_file.unlink(missing_ok=True)
    else:
        save_style(options["style"], style_file)
        log(f"Figures drawn with a customized style (saved in figures/{STYLE_FILE})")
    sets = {ALL_REGIONS: render(tables, options, out_dir, log=log, should_stop=should_stop,
                                on_figure=step)}
    for region in regions:
        if should_stop():
            break
        sets[region] = render(tables, options, out_dir / "by_region" / region, only=region,
                              log=log, should_stop=should_stop, on_figure=step)
    if on_progress:
        on_progress(total, total)
    return sets


def existing_figures(run_dir):
    """Figure sets already saved in a run folder, for reopening a run."""
    figures_dir = Path(run_dir) / "figures"
    labels = {stem.split("_")[0]: label for label, stem, _ in figure_plan(DEFAULT_OPTIONS)}

    def listing(folder):
        def number(p):
            head = p.stem.split("_")[0]
            return int(head[3:]) if head[3:].isdigit() else 99
        out = []
        for png in sorted(folder.glob("Fig*.png"), key=lambda p: (number(p), p.stem)):
            head = png.stem.split("_")[0]
            base = labels.get(head, png.stem)
            variant = [text for tag, text in (("_linear", "linear"), ("_with_self", "with self"),
                                              ("_circular", "circular")) if tag in png.stem]
            out.append((f"{base}   [{', '.join(variant)}]" if variant else base, png))
        return out

    sets = {}
    if figures_dir.exists():
        main = listing(figures_dir)
        if main:
            sets[ALL_REGIONS] = main
        by_region = figures_dir / "by_region"
        if by_region.exists():
            for folder in sorted(p for p in by_region.iterdir() if p.is_dir()):
                found = listing(folder)
                if found:
                    sets[folder.name] = found
    return sets
