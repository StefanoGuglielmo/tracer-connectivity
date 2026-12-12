"""Command line: run_analysis.py and make_figures.py."""

import argparse
import sys
from pathlib import Path

import pandas as pd

from . import figures, pipeline, provenance, report
from .figures import customize
from .config import Config, RunSpec, check_run_name

REGION_HELP = """Regions: atlas acronym or id ("RSPv", "382"), or a named group of
non-overlapping structures ("PHR=ENT+POR"). Regions must not overlap and must be
at or above the analysis level used for injection QC and ranking (Allen summary
structures). Targets default to the sources."""

ANALYSE_EPILOG = REGION_HELP + """

Examples
  python run_analysis.py --list-regions hippocampal
  python run_analysis.py --sources ENT RSP
  python run_analysis.py --sources ACA PL ILA --targets MOs ORB "THant=AV+AM+AD" --figures
  python run_analysis.py --sources CLA SUB --region-threshold CLA=0.5
  python run_analysis.py --spec output/my_run/run_parameters.json --name my_run_again

If no experiment of a source region reaches the QC threshold, the program shows
that region's injection fractions and asks for a threshold for that region only
(or give it in advance with --region-threshold). Experiments not yet in the
cache are downloaded once (a few seconds each) and reused afterwards.
Outputs: <output folder>/<name>/ (CSV tables, run_parameters.json, run_log.txt).
"""


def _parse_thresholds(items):
    out = {}
    for item in items:
        region, _, value = item.partition("=")
        try:
            out[region.strip()] = float(value)
        except ValueError:
            raise ValueError(f"--region-threshold expects REGION=VALUE, got {item!r}") from None
        if not 0 < out[region.strip()] <= 1:
            raise ValueError(f"--region-threshold {item!r}: value must be in (0, 1]")
    return out


def _ask_threshold(row):
    print(f"\n{row['region']}: no experiment reaches the QC threshold {row['threshold']:g}.")
    print(f"  {row['n_experiments']} experiments with primary injection in {row['region']}; "
          f"fraction of the injection inside {row['region']}: median "
          f"{row['median_fraction']:.2f}, max {row['max_fraction']:.3f}")
    print("  experiments reaching " + ", ".join(
        f"{lvl}: {row[f'n_at_{lvl}']}" for lvl in ("0.9", "0.8", "0.7", "0.6", "0.5")))
    if not sys.stdin.isatty():
        print("  (not interactive: threshold kept; use --region-threshold to change it)")
        return None
    while True:
        answer = input(f"  Threshold for {row['region']} [Enter = keep {row['threshold']:g}]: ")
        if not answer.strip():
            return None
        try:
            value = float(answer)
            if 0 < value <= 1:
                return value
        except ValueError:
            pass
        print("  Please enter a number between 0 and 1.")


def list_regions(session, text, excluded_types=()):
    table = session.region_catalogue(excluded_types)
    if text:
        t = text.lower()
        table = table[table["acronym"].str.lower().str.contains(t, regex=False)
                      | table["name"].str.lower().str.contains(t, regex=False)]
    table = table.sort_values("acronym")
    pd.set_option("display.width", 160)
    pd.set_option("display.max_rows", 2000)
    print(table[["acronym", "name", "structure_id", "n_experiments", "is_partition"]]
          .rename(columns={"n_experiments": "experiments", "is_partition": "analysis_level"})
          .to_string(index=False))
    print(f"\n{len(table)} selectable regions. 'experiments' = experiments with the primary "
          "injection in that region (before QC).")


def analyse_main(argv=None):
    parser = argparse.ArgumentParser(
        description="Injection QC, projection strength and rank for any set of brain regions.",
        epilog=ANALYSE_EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sources", nargs="+", help="source (injected) regions")
    parser.add_argument("--targets", nargs="+", help="target regions (default: the sources)")
    parser.add_argument("--spec", help="settings file or run_parameters.json of an earlier run")
    parser.add_argument("--name", help="output sub-folder (default: region names)")
    parser.add_argument("--threshold", type=float, help="injection QC threshold (default 0.95)")
    parser.add_argument("--region-threshold", action="append", default=[],
                        metavar="REGION=VALUE", help="QC threshold for one source region")
    parser.add_argument("--low-n", type=int, help="flag connections with fewer experiments "
                        "as exploratory (default 5)")
    parser.add_argument("--max-target-spill", type=float,
                        help="changes the QC rule: use an experiment for a target only if its "
                             "injection fraction in the target is <= this (default 0)")
    parser.add_argument("--include-target-defined", action="store_true",
                        help="also use target-defined experiments (Ai75 mice, retrograde "
                             "CAV2-Cre in a target), which label only the source neurons "
                             "projecting to that target; excluded by default")
    parser.add_argument("--include-sypegfp", action="store_true",
                        help="also use SypEGFP experiments, which label synaptic terminals "
                             "instead of whole axons; excluded by default")
    parser.add_argument("--ipsi-contra", action="store_true",
                        help="also measure each projection in the injected and the other "
                             "hemisphere (contra/ipsi ratio, laterality index)")
    parser.add_argument("--figures", action="store_true", help="also draw all figures")
    parser.add_argument("--list-regions", nargs="?", const="", metavar="TEXT",
                        help="list selectable regions (optionally matching TEXT) and exit")
    parser.add_argument("--verify", metavar="RUN_DIR",
                        help="check a saved run and the cached input data against its "
                             "run_manifest.json, then exit")
    parser.add_argument("--output-dir", help="folder for runs (default: ./output)")
    parser.add_argument("--cache-dir", help="atlas data cache (default: ./allen_cache)")
    args = parser.parse_args(argv)

    try:
        base = Config(cache_dir=args.cache_dir, output_dir=args.output_dir)
        if args.verify:
            return verify_run(args.verify, base.cache_dir)
        session = pipeline.Session(base)
        if args.list_regions is not None:
            listing = Config(include_target_defined=args.include_target_defined,
                             include_sypegfp=args.include_sypegfp)
            list_regions(session, args.list_regions, listing.excluded_types())
            return 0

        spec = pipeline.load_spec(args.spec) if args.spec else RunSpec(sources=[])
        if args.sources:
            spec.sources, spec.targets = args.sources, args.targets
        elif args.targets:
            spec.targets = args.targets
        if not spec.sources:
            parser.error("give --sources (or --spec)")
        if args.threshold is not None:
            spec.qc_threshold = args.threshold
        if args.low_n is not None:
            spec.low_n = args.low_n
        if args.max_target_spill is not None:
            spec.max_target_spill = args.max_target_spill
            print(f"NOTE: maximum injection in target set to {spec.max_target_spill} "
                  "(default 0); this changes which experiments are used for each connection.")
        if args.include_target_defined:
            spec.include_target_defined = True
        if args.include_sypegfp:
            spec.include_sypegfp = True
        if args.ipsi_contra:
            spec.ipsi_contra = True
        spec.region_thresholds = {**spec.region_thresholds,
                                  **_parse_thresholds(args.region_threshold)}
        name = check_run_name(args.name or spec.name or spec.default_name())
        cfg = spec.config(base)

        plan = pipeline.plan(session, spec.sources, spec.targets, cfg)
        thresholds = dict(spec.region_thresholds)
        unknown = set(thresholds) - {r.name for r in plan["sources"]}
        if unknown:
            raise ValueError(f"--region-threshold for regions that are not sources: "
                             f"{sorted(unknown)}")
        print(f"{plan['n_experiments']} experiments with primary injection in the source "
              f"regions: {plan['per_region']}")
        if plan["excluded"]:
            print(f"Excluded: {pipeline.describe_excluded(plan['excluded'])} experiments "
                  "(see --include-target-defined, --include-sypegfp)")
        if plan["n_to_download"]:
            minutes = plan["minutes_to_download"]
            print(f"First run with these regions: {plan['n_to_download']} experiments are "
                  "downloaded from the Allen Institute ("
                  + ("less than a minute" if minutes < 1 else f"about {minutes:.0f} min")
                  + ", internet needed). They are kept in the cache, so later runs start "
                  "in seconds.")
        log = pipeline.RunLog(print)
        loaded = pipeline.load(session, spec.sources, spec.targets, log=log, cfg=cfg)
        preview = pipeline.threshold_preview(loaded, cfg, thresholds)
        for _, row in preview[preview["n_accepted"] == 0].iterrows():
            if row["region"] in thresholds or row["n_experiments"] == 0:
                continue
            value = _ask_threshold(row)
            if value is not None:
                thresholds[row["region"]] = value
        results = pipeline.analyse(loaded, cfg, thresholds, log=log, name=name)
    except (ValueError, pipeline.LoadError, FileNotFoundError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    out_dir = cfg.output_dir / name
    pipeline.save(results, out_dir, log.lines)
    tables = figures.load_run(out_dir)
    report.write_summary(tables, out_dir)
    _print_summary(results)
    if args.figures:
        sets = figures.render_all(tables, {}, out_dir / "figures", log=print)
        print(f"{len(sets[figures.ALL_REGIONS])} figures in {out_dir / 'figures'}")
    print(f"\nSaved in {out_dir}")
    return 0


def verify_run(run_dir, cache_dir):
    problems = provenance.verify(run_dir, cache_dir)
    for problem in problems:
        print(problem)
    print("Run and input data match the manifest." if not problems
          else f"{len(problems)} differences from the manifest.")
    return 1 if problems else 0


def _print_summary(results):
    pd.set_option("display.width", 200)
    fmt = {"float_format": lambda v: f"{v:.4g}", "index": False}
    meta = results["metadata"]
    print(f"\nSources: {meta['sources']}\nTargets: {meta['targets']}")
    print(f"QC thresholds {meta['qc_thresholds']}; rank pool {meta['rank_pool_size']} regions "
          f"(excluded: {', '.join(meta['excluded_structures'])})")
    print("\nQC decisions:")
    print(results["rejections"].to_string(index=False))
    print("\nStrength (median " + meta["value_label"].lower() + "):")
    print(results["strength_cells"][["source", "target", "n_cohort", "n_absent", "n_nan",
                                     "n_zero", "n_valid", "median", "q25", "q75",
                                     "low_n"]].to_string(**fmt))
    print("\nRank:")
    print(results["rank_cells"][["source", "target", "n_cohort", "n_ranked", "median_rank",
                                 "q25_rank", "q75_rank", "pct_top10_of_cohort",
                                 "low_n"]].to_string(**fmt))
    if "ipsi_contra_cells" in results:
        print("\nIpsi/contra (medians; ratio = contra/ipsi, LI = laterality index):")
        print(results["ipsi_contra_cells"][["source", "target", "n_paired", "ipsi_median",
                                            "contra_median", "ratio_median", "ratio_n",
                                            "laterality_index_median", "low_n"]]
              .to_string(**fmt))
    if meta["sources_without_data"]:
        print(f"\nWARNING: no accepted experiment for {meta['sources_without_data']}")


FIGURES_EPILOG = """Writes PNG (300 dpi), SVG and PDF to <run>/figures/:
  Fig1_injection_QC        injection localisation of every experiment (QC thresholds dashed)
  Fig2_strength_<scale>    strength of every experiment, per connection
  Fig3_reciprocal_<scale>  A->B next to B->A (only if both directions exist)
  Fig4_matrix_<scale>      median strength matrix (self connections not coloured)
  Fig5_rank                rank of each target among all brain regions
  Fig6_network_<layout>    network of connections (positions not anatomical)
  Fig7_target_profile      strongest targets of each source across the whole brain
  Fig8_injection_coronal   injection sites on coronal atlas sections
  Fig9_projection_map      brain-wide projection strength on coronal atlas sections
  Fig10_connection_summary dot matrix: size = median strength, colour = target rank
  Fig11_strongest_connections  the strongest connections, sorted
With --per-region, also one set per source region (all figures except 4 and 10)
in figures/by_region/<region>/ (regions without accepted experiments are skipped).
"""


def figures_main(argv=None):
    parser = argparse.ArgumentParser(description="Figures from a saved run (no data reloaded).",
                                     epilog=FIGURES_EPILOG,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--name", help="run folder name in the output folder")
    where.add_argument("--run-dir", help="path of a run folder")
    parser.add_argument("--output-dir", help="folder for runs (default: ./output)")
    parser.add_argument("--scale", choices=["log", "linear"], default="log",
                        help="scale for strength (figures 2-4, 6, 9, 10)")
    parser.add_argument("--include-self", action="store_true",
                        help="also plot self connections (source = target) in figures 2 and 5")
    parser.add_argument("--top", type=int, default=25,
                        help="number of strongest targets in the target profile")
    parser.add_argument("--min-n", type=int, default=1,
                        help="network: draw only connections with at least this many experiments")
    parser.add_argument("--layout", choices=["spring", "circular"], default="spring")
    parser.add_argument("--network-top", type=int, default=0,
                        help="network: draw only the N strongest connections (0 = all)")
    parser.add_argument("--top-connections", type=int, default=30,
                        help="number of connections in the strongest-connections figure")
    parser.add_argument("--per-region", action="store_true",
                        help="also save one figure set per source region")
    parser.add_argument("--split-lines", action="store_true",
                        help="draw Cre-line and wild-type experiments with different markers "
                             "(default: drawn together)")
    style = parser.add_mutually_exclusive_group()
    style.add_argument("--figure-style", metavar="FILE",
                       help="figure style saved from the application (colours, fonts, axes, "
                            "sizes). Default: the style saved with the run's figures, if any")
    style.add_argument("--default-style", action="store_true",
                       help="draw with the default style (removes the run's saved style)")
    args = parser.parse_args(argv)

    if args.run_dir:
        run_dir = Path(args.run_dir)
    else:
        run_dir = Config(output_dir=args.output_dir).output_dir / args.name
    try:
        tables = figures.load_run(run_dir)
    except FileNotFoundError as error:
        print(f"ERROR: {error}; run run_analysis.py first.", file=sys.stderr)
        return 1
    options = {"scale": args.scale, "self": args.include_self, "top": args.top,
               "min_n": args.min_n, "layout": args.layout,
               "top_connections": args.top_connections, "network_top": args.network_top,
               "split_lines": args.split_lines}
    try:
        if args.figure_style:
            options["style"] = customize.load_style(args.figure_style)
        elif not args.default_style:
            options["style"] = customize.run_style(run_dir / "figures")
    except (OSError, ValueError) as error:
        print(f"ERROR: cannot read the figure style: {error}", file=sys.stderr)
        return 1
    sets = figures.render_all(tables, options, run_dir / "figures", per_region=args.per_region,
                              log=print)
    for name, files in sets.items():
        print(f"{name}: {len(files)} figures")
    print(f"Saved in {run_dir / 'figures'} (PNG, SVG, PDF)")
    return 0
