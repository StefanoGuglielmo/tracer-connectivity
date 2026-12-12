"""Strip plots of single experiments: injection QC (Fig1), strength (Fig2),
A->B next to B->A (Fig3) and rank (Fig5)."""

import numpy as np

from .style import (P, column_width, has_target_defined, jitter, kinds, log_floor, marker_legend,
                    plt, scatter, set_column_labels, sources_of, value_label)

def figure_qc(tables, only=None):
    meta = tables["metadata"]
    qc = tables["experiment_qc"]
    sources = sources_of(meta, only)
    default = float(meta["config"]["qc_threshold"])
    thresholds = {r: float(meta.get("qc_thresholds", {}).get(r, default)) for r in sources}

    fig, ax = plt.subplots(figsize=(max(3.8, 1.1 * len(sources) + 2.0), 4.4))
    labels = []
    for i, region in enumerate(sources):
        rows = qc[qc["primary_region"] == region]
        frac = rows[f"inj_{region}"].to_numpy(float)
        x = i + jitter(len(rows), seed=i)
        ok = rows["accepted"].astype(str).str.lower().eq("true").to_numpy()
        scatter(ax, x[~ok], frac[~ok], kinds(rows)[~ok], P.rejected, size=34)
        scatter(ax, x[ok], frac[ok], kinds(rows)[ok], P.accepted, size=42)
        ax.plot([i - 0.42, i + 0.42], [thresholds[region]] * 2, color=P.text, lw=1.3, ls="--",
                zorder=2)
        labels.append(f"{region}\n{ok.sum()} of {len(rows)}")
    ax.set_xticks(range(len(sources)), labels)
    ax.set_xlim(-0.6, len(sources) - 0.4)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("Injected region (accepted of all experiments)")
    ax.set_ylabel("Fraction of injection in the region")
    ax.yaxis.grid(True, color=P.grid, lw=0.6)
    ax.set_axisbelow(True)
    from matplotlib.lines import Line2D
    marker_legend(ax, target_defined=has_target_defined(tables), together="accepted", extra=[
        Line2D([], [], marker="o", ls="", color=P.rejected, markeredgecolor="white",
               label="rejected"),
        Line2D([], [], color=P.text, lw=1.3, ls="--", label="QC threshold")])
    return fig


def figure_strength(tables, scale="log", include_self=False, only=None):
    meta = tables["metadata"]
    values = tables["strength_experiments"].copy()
    connections = tables["strength_cells"]
    sources = sources_of(meta, only)
    targets = list(meta["targets"])
    columns = [(s, t) for s in sources for t in targets if include_self or s != t]
    if not columns:
        raise ValueError("No inter-regional connection to plot (sources equal targets and "
                         "include_self is False).")

    numeric = values[values["state"].isin(["zero", "positive"])]
    has_zero = (numeric["state"] == "zero").any()
    log = scale == "log"
    floor, y_of = log_floor(numeric["value"].to_numpy(float), log)

    fig, ax = plt.subplots(figsize=(column_width(len(columns)), 5.0))
    tick_labels = []

    for k, (s, t) in enumerate(columns):
        conn = connections[(connections["source"] == s) & (connections["target"] == t)].iloc[0]
        pts = numeric[(numeric["source"] == s) & (numeric["target"] == t)]
        colour = P.accepted
        x = k + jitter(len(pts), width=0.22, seed=k)
        scatter(ax, x, y_of(pts["value"]), kinds(pts), colour, size=40)
        if int(conn["n_valid"]):
            med, q25, q75 = (float(conn[c]) for c in ("median", "q25", "q75"))
            mark = P.text
            ax.plot([k, k], y_of([q25, q75]), color=mark, lw=1.8, zorder=5,
                    solid_capstyle="round")
            ax.plot([k - 0.3, k + 0.3], y_of([med, med]), color=mark, lw=2.8, zorder=6,
                    solid_capstyle="round")
        missing = int(conn["n_absent"]) + int(conn["n_nan"])
        tick_labels.append(f"{t}" + (f"\n+{missing} missing" if missing else ""))

    # source group labels and separators
    for i, s in enumerate(sources):
        idx = [k for k, c in enumerate(columns) if c[0] == s]
        if not idx:
            continue
        ax.text(np.mean(idx), 1.02, f"from {s}", ha="center", va="bottom", fontsize=12.5,
                color=P.text, transform=ax.get_xaxis_transform())
        if idx[0] > 0:
            ax.axvline(idx[0] - 0.5, color=P.grid, lw=0.8, zorder=1)

    set_column_labels(ax, tick_labels)
    ax.set_xlabel("Target")
    ax.set_xlim(-0.6, len(columns) - 0.4)
    if log:
        ax.set_yscale("log")
        if has_zero:
            ax.axhline(floor * 1.8, color=P.grid, lw=0.8, ls=":")
            ticks = [t for t in ax.get_yticks() if t > floor * 2]
            ax.set_yticks([floor] + ticks, ["0"] + [f"{t:g}" for t in ticks])
            ax.set_ylim(floor / 1.6, None)
    else:
        ax.set_ylim(bottom=0)
    ax.set_ylabel(value_label(meta) + (" (log)" if log else ""))
    ax.yaxis.grid(True, color=P.grid, lw=0.6, which="major")
    ax.set_axisbelow(True)
    marker_legend(ax, target_defined=has_target_defined(tables))
    return fig


def reciprocal_pairs(meta, only=None):
    sources, targets = list(meta["sources"]), list(meta["targets"])
    pairs = []
    for i, a in enumerate(sources):
        for b in sources[i + 1:]:
            if b in targets and a in targets and (only is None or only in (a, b)):
                pairs.append((only, b if a == only else a) if only else (a, b))
    return pairs


def figure_reciprocal(tables, scale="log", only=None):
    meta = tables["metadata"]
    pairs = reciprocal_pairs(meta, only)
    if not pairs:
        return None
    values = tables["strength_experiments"]
    connections = tables["strength_cells"]
    numeric = values[values["state"].isin(["zero", "positive"])]
    log = scale == "log"
    floor, y_of = log_floor(numeric["value"].to_numpy(float), log)

    columns = [c for a, b in pairs for c in ((a, b), (b, a))]
    fig, ax = plt.subplots(figsize=(column_width(len(columns), wide=0.75), 5.2))
    labels = []
    for k, (s, t) in enumerate(columns):
        conn = connections[(connections["source"] == s) & (connections["target"] == t)].iloc[0]
        pts = numeric[(numeric["source"] == s) & (numeric["target"] == t)]
        x = k + jitter(len(pts), width=0.2, seed=k)
        scatter(ax, x, y_of(pts["value"]), kinds(pts), P.accepted, size=40)
        if int(conn["n_valid"]):
            med, q25, q75 = (float(conn[c]) for c in ("median", "q25", "q75"))
            ax.plot([k, k], y_of([q25, q75]), color=P.text, lw=1.8, zorder=5)
            ax.plot([k - 0.28, k + 0.28], y_of([med, med]), color=P.text, lw=2.8, zorder=6)
        missing = int(conn["n_absent"]) + int(conn["n_nan"])
        labels.append(f"{s}\n→ {t}" + (f"\n+{missing} missing" if missing else ""))
        if k % 2 == 1 and k < len(columns) - 1:
            ax.axvline(k + 0.5, color=P.grid, lw=0.8, zorder=1)
    set_column_labels(ax, labels)
    ax.set_xlim(-0.6, len(columns) - 0.4)
    if log:
        ax.set_yscale("log")
    else:
        ax.set_ylim(bottom=0)
    ax.set_ylabel(value_label(meta) + (" (log)" if log else ""))
    ax.yaxis.grid(True, color=P.grid, lw=0.6)
    ax.set_axisbelow(True)
    marker_legend(ax, target_defined=has_target_defined(tables))
    return fig


def figure_rank(tables, include_self=False, only=None):
    meta = tables["metadata"]
    ranks = tables["rank_experiments"]
    connections = tables["rank_cells"]
    sources, targets = sources_of(meta, only), list(meta["targets"])
    columns = [(s, t) for s in sources for t in targets if include_self or s != t]
    if not columns:
        raise ValueError("No inter-regional connection to plot.")

    fig, ax = plt.subplots(figsize=(column_width(len(columns)), 5.0))
    labels = []
    for k, (s, t) in enumerate(columns):
        conn = connections[(connections["source"] == s) & (connections["target"] == t)].iloc[0]
        pts = ranks[(ranks["source"] == s) & (ranks["target"] == t) & ranks["rank"].notna()]
        x = k + jitter(len(pts), width=0.22, seed=k)
        scatter(ax, x, pts["rank"].to_numpy(float), kinds(pts), P.accepted, size=40)
        if int(conn["n_ranked"]):
            med, q25, q75 = (float(conn[c]) for c in ("median_rank", "q25_rank", "q75_rank"))
            ax.plot([k, k], [q25, q75], color=P.text, lw=1.8, zorder=5)
            ax.plot([k - 0.3, k + 0.3], [med, med], color=P.text, lw=2.8, zorder=6)
        unranked = int(conn["n_cohort"]) - int(conn["n_ranked"])
        labels.append(f"{t}" + (f"\n+{unranked} not ranked" if unranked else ""))
    for s in sources:
        idx = [k for k, c in enumerate(columns) if c[0] == s]
        if not idx:
            continue
        ax.text(np.mean(idx), 1.02, f"from {s}", ha="center", va="bottom", fontsize=12.5,
                color=P.text, transform=ax.get_xaxis_transform())
        if idx[0] > 0:
            ax.axvline(idx[0] - 0.5, color=P.grid, lw=0.8, zorder=1)

    pool = int(meta["rank_pool_size"])
    ax.set_yscale("log")
    ax.set_ylim(pool * 1.1, 0.8)
    ticks = [t for t in (1, 2, 5, 10, 20, 50, 100, 200, 500) if t <= pool]
    ax.set_yticks(ticks, [str(t) for t in ticks])
    ax.minorticks_off()
    set_column_labels(ax, labels)
    ax.set_xlim(-0.6, len(columns) - 0.4)
    ax.set_xlabel("Target")
    ax.set_ylabel(f"Rank among {pool} brain regions (1 = strongest)")
    ax.yaxis.grid(True, color=P.grid, lw=0.6)
    ax.set_axisbelow(True)
    marker_legend(ax, target_defined=has_target_defined(tables))
    return fig
