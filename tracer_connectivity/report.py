"""Human-readable run summary (summary.html in each run folder; Summary tab in the GUI).

Built only from the saved tables, like the figures.
"""

import html
from pathlib import Path

import numpy as np
import pandas as pd


def _fmt(v, digits=3):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "-"
    if isinstance(v, (float, np.floating)):
        return f"{v:.{digits}g}"
    return html.escape(str(v))


# summary.html (saved in the run folder) uses the light palette; the desktop application
# shows the same summary in its dark palette
LIGHT = {"text": "#0f1c30", "text2": "#4a5770", "accent": "#1f4fb8", "border": "#e2e7ee",
         "row_alt": "#f8fafc", "warn": "#b4620b", "warn_soft": "#fdf1e2"}
DARK = {"text": "#ececee", "text2": "#a3a5ab", "accent": "#9db8ff", "border": "#2a2b30",
        "row_alt": "#1b1c20", "warn": "#e0b25e", "warn_soft": "#322918"}
_palette = LIGHT


def _style(p):
    return (f"<style>body{{font-family:'Inter','Segoe UI',sans-serif;font-size:10pt;"
            f"color:{p['text']}}}"
            f"h2{{font-size:16pt;font-weight:600;margin-bottom:2px}}"
            f"h3{{font-size:11.5pt;color:{p['accent']};margin-top:18px;margin-bottom:6px}}"
            f"td,th{{padding:5px 10px;text-align:left}}"
            f"th{{background-color:{p['row_alt']};color:{p['text2']};font-weight:600;"
            f"border-bottom:1px solid {p['border']}}}"
            f"table{{border-collapse:collapse;margin-bottom:6px}}"
            f".meta{{color:{p['text2']}}} .warn{{color:{p['warn']}}}</style>")


def _table(frame, columns, headers, flag=None):
    rows = []
    for i, (_, r) in enumerate(frame.iterrows()):
        if flag is not None and bool(flag(r)):
            style = (f' style="background-color:{_palette["warn_soft"]};'
                     f'color:{_palette["warn"]}"')
        else:
            style = f' style="background-color:{_palette["row_alt"]}"' if i % 2 else ""
        cells = "".join(f"<td>{_fmt(r[c])}</td>" for c in columns)
        rows.append(f"<tr{style}>{cells}</tr>")
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    return f'<table cellspacing="0"><tr>{head}</tr>{"".join(rows)}</table>'


def _bool(series):
    return series.astype(str).str.lower().eq("true")


def _experiment_note(meta, cfg):
    if "include_target_defined" not in cfg:
        return "all experiment types"
    used = ["wild type and Cre lines"]
    if cfg["include_target_defined"]:
        used.append("target-defined experiments (label only source neurons projecting to "
                    "one target)")
    if cfg.get("include_sypegfp", True):
        used.append("SypEGFP experiments (synaptic terminals)")
    note = "; ".join(used)
    excluded = meta.get("excluded_experiments")
    if excluded is None and meta.get("n_target_defined_excluded"):      # version 2.1
        excluded = {"target-defined": meta["n_target_defined_excluded"]}
    if excluded:
        note += "; excluded: " + ", ".join(f"{n} {t}" for t, n in excluded.items())
    return note


def summary_html(tables, run_dir=None, dark=False):
    """HTML summary of a run; dark=True for the desktop application."""
    global _palette
    _palette = DARK if dark else LIGHT
    try:
        return _summary_html(tables, run_dir)
    finally:
        _palette = LIGHT


def _summary_html(tables, run_dir):
    meta = tables["metadata"]
    cfg = meta.get("config", {})
    label = meta.get("value_label", "Normalized projection volume")
    parts = [_style(_palette)]
    title = meta.get("name") or (Path(run_dir).name if run_dir else "run")
    parts.append(f"<h2>{html.escape(title)}</h2>")
    parts.append(f"<p class='meta'>Created {html.escape(meta.get('created', '?'))} · software "
                 f"{html.escape(str(meta.get('software_version', '1.x')))}"
                 + (f"<br>Folder: {html.escape(str(run_dir))}" if run_dir else "") + "</p>")

    def defs(d):
        return ", ".join(html.escape(k) if len(v) == 1 else
                         f"{html.escape(k)} (group of {len(v)})" for k, v in d.items())
    parts.append("<h3>Regions</h3>"
                 f"<p>Sources: {defs(meta['sources'])}<br>Targets: {defs(meta['targets'])}</p>")
    default = cfg.get("qc_threshold", 0.95)
    special = {k: v for k, v in meta.get("qc_thresholds", {}).items() if v != default}
    parts.append("<h3>Parameters</h3><p>"
                 f"Injection QC threshold {default}"
                 + (f" (region-specific: {', '.join(f'{k} {v}' for k, v in special.items())})"
                    if special else "")
                 + f"; maximum injection fraction in a target {cfg.get('max_target_spill', 0)}"
                 + f"; low-n flag n &lt; {cfg.get('low_n', 5)}"
                 + f"<br>Rank pool: {meta.get('rank_pool_size')} regions; excluded from the "
                 f"analysis: {html.escape(', '.join(meta.get('excluded_structures', [])))}"
                 + f"<br>Measure: {html.escape(label)}"
                 + f"<br>Experiments: {_experiment_note(meta, cfg)}</p>")

    warnings = []
    for s in meta.get("sources_without_data", []):
        warnings.append(f"No experiment of {html.escape(s)} passed injection QC: its "
                        "connections have no data.")
    cells = tables.get("strength_cells")
    if cells is not None and len(cells):
        inter = cells[~_bool(cells["is_self"])]
        low = inter[_bool(inter["low_n"])]
        if len(low):
            warnings.append(f"{len(low)} of {len(inter)} inter-regional connections have fewer "
                            f"than {cfg.get('low_n', 5)} valid experiments (exploratory).")
        missing = inter[(inter["n_absent"] + inter["n_nan"]) > 0]
        if len(missing):
            warnings.append(f"{len(missing)} connections have absent or NaN values "
                            "(counted, never treated as zero).")
    if warnings:
        parts.append("<h3 class='warn'>Warnings</h3><ul class='warn'>"
                     + "".join(f"<li>{w}</li>" for w in warnings) + "</ul>")

    qc = tables.get("experiment_qc")
    if qc is not None:
        acc = _bool(qc["accepted"])
        rows = []
        for region in meta["sources"]:
            mine = qc[qc["primary_region"] == region]
            ok = mine[acc[mine.index]]
            kind = ok.get("experiment_type", pd.Series("standard", index=ok.index))
            rows.append({"region": region, "n": len(mine), "accepted": len(ok),
                         "cre": int(_bool(ok["is_cre"]).sum()),
                         "wt": int((ok["transgenic_line"] == "wild-type").sum()),
                         "td": int((kind == "target-defined").sum()),
                         "syp": int((kind == "SypEGFP").sum()),
                         "threshold": meta.get("qc_thresholds", {}).get(region, default),
                         "median": float(mine[f"inj_{region}"].median()) if len(mine) else np.nan})
        rows = pd.DataFrame(rows)
        columns = ["region", "n", "accepted", "cre", "wt", "threshold", "median"]
        headers = ["Source", "Experiments", "Accepted", "Cre line", "Wild type", "Threshold",
                   "Median fraction in region"]
        for key, header in (("syp", "SypEGFP"), ("td", "Target-defined")):
            if rows[key].any():
                columns.insert(5, key)
                headers.insert(5, header)
        parts.append("<h3>Injection QC</h3>" + _table(rows, columns, headers,
                                                      flag=lambda r: r["accepted"] == 0))

    if cells is not None and len(cells):
        ranks = tables["rank_cells"].set_index(["source", "target"])["median_rank"]
        view = cells[~_bool(cells["is_self"])].copy()
        view["median_rank"] = [ranks.get((a, b), np.nan)
                               for a, b in zip(view["source"], view["target"])]
        view["iqr"] = [f"{_fmt(a)}-{_fmt(b)}" if np.isfinite(a) else "-"
                       for a, b in zip(view["q25"], view["q75"])]
        view = view.sort_values("median", ascending=False, na_position="last")
        parts.append(f"<h3>Connections (median {html.escape(label.lower())})</h3>"
                     "<p>Sorted by median strength; orange = fewer valid experiments than the "
                     "low-n flag. Anterograde labelling, not functional connectivity.</p>"
                     + _table(view, ["source", "target", "n_valid", "median", "iqr",
                                     "median_rank", "n_absent", "n_nan"],
                              ["Source", "Target", "n", "Median", "IQR", "Median rank",
                               "Absent", "NaN"], flag=lambda r: _bool(pd.Series([r["low_n"]]))[0]))
    lateral = tables.get("ipsi_contra_cells")
    if lateral is not None and len(lateral):
        parts.append(_ipsi_contra_section(lateral, tables["ipsi_contra_injections"], label))
    return "\n".join(parts)


def _ipsi_contra_section(cells, sides, label):
    known = sides[sides["injection_side"].notna()]
    partial = int((known["side_fraction"] < 1).sum())
    disagree = int(_bool(sides["sides_agree"].fillna(True)).eq(False).sum())
    n_left = int((known["injection_side"] == "left").sum())
    notes = [f"Injected hemisphere from the injection volumes: {n_left} left, "
             f"{len(known) - n_left} right"
             + (f", {len(sides) - len(known)} undetermined" if len(known) < len(sides) else "")
             + f". {partial} injections extend into the other hemisphere (share per experiment "
             "in ipsi_contra_injections.csv)."]
    if disagree:
        notes.append(f"<span class='warn'>{disagree} injections lie on the other side of the "
                     "midline from their injection coordinate.</span>")
    view = cells.copy()
    view["n"] = np.where(_bool(view["is_self"]), view["contra_n"], view["n_paired"])
    view["ipsi"] = np.where(_bool(view["is_self"]), "injection site",
                            view["ipsi_median"].map(_fmt))
    return ("<h3>Ipsilateral and contralateral projections</h3>"
            f"<p>Median {html.escape(label.lower())} in the injected (ipsi) and the other "
            "(contra) hemisphere. Ratio and laterality index (contra - ipsi)/(contra + ipsi) "
            "are medians of the per-experiment values; the ratio is undefined when ipsi is "
            "0. " + " ".join(notes) + "</p>"
            + _table(view, ["source", "target", "n", "ipsi", "contra_median", "ratio_median",
                            "ratio_n", "laterality_index_median", "n_ipsi_zero"],
                     ["Source", "Target", "n", "Ipsi", "Contra", "Contra/ipsi", "n ratio",
                      "Laterality index", "Ipsi = 0"],
                     flag=lambda r: _bool(pd.Series([r["low_n"]]))[0]))


def write_summary(tables, run_dir):
    path = Path(run_dir) / "summary.html"
    path.write_text("<html><head><meta charset='utf-8'></head><body>"
                    + summary_html(tables, run_dir) + "</body></html>", encoding="utf-8")
    return path
