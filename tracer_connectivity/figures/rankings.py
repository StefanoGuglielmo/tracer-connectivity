"""Brain-wide target profile (Fig7) and strongest connections (Fig11)."""

import numpy as np

from .matrices import connection_table, rank_colour, rank_legend_handles
from .style import (P, not_available, plt, sources_of, value_label)

def figure_target_profile(tables, top=25, only=None):
    meta = tables["metadata"]
    prof = tables["target_profile"]
    sources = sources_of(meta, only)
    panels = []
    for s in sources:
        rows = prof[(prof["source"] == s) & prof["median"].notna()].sort_values(
            "median", ascending=False)
        shown = rows.head(top)
        extra = rows[rows["is_selected_region"] & ~rows.index.isin(shown.index)]
        panels.append((s, shown, extra))
    n_rows = max(len(p[1]) + len(p[2]) + (1 if len(p[2]) else 0) for p in panels)
    ncols = min(len(sources), 3)
    nrows = int(np.ceil(len(sources) / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(4.4 * ncols, 0.24 * n_rows * nrows + 1.6),
                             squeeze=False, sharex=True)
    for ax in axes.flat[len(sources):]:
        ax.axis("off")
    for ax, (s, shown, extra) in zip(axes.flat, panels):
        order = list(shown.itertuples()) + ([None] if len(extra) else []) + list(extra.itertuples())
        if not order:
            ax.set_yticks([])
            ax.set_xscale("log")
            ax.text(0.5, 0.5, f"from {s}\nno accepted experiment", transform=ax.transAxes,
                    ha="center", va="center", fontsize=11, color=P.text2)
            continue
        labels = []
        for y, row in enumerate(order):
            if row is None:
                labels.append("…")
                continue
            colour = P.accepted if row.is_selected_region else P.rejected
            ax.plot([row.q25, row.q75], [y, y], color=colour, lw=1.8, zorder=2)
            ax.scatter([row.median], [y], s=46, color=colour, edgecolor="white",
                       linewidth=0.6, zorder=3)
            rank = f"{int(row.rank_of_median)}. " if not np.isnan(row.rank_of_median) else ""
            labels.append(f"{rank}{row.target}")
        ax.set_yticks(range(len(order)), labels)
        for tick, row in zip(ax.get_yticklabels(), order):
            if row is not None and row.is_selected_region:
                tick.set_color(P.accepted)
                tick.set_fontweight("bold")
        ax.set_ylim(len(order) - 0.5, -0.5)
        ax.set_xscale("log")
        ax.xaxis.grid(True, color=P.grid, lw=0.6)
        ax.set_axisbelow(True)
        ax.set_xlabel(value_label(meta))
        ax.xaxis.set_tick_params(labelbottom=True)
        n = int(shown["n_source_accepted"].iloc[0]) if len(shown) else 0
        ax.text(0.98, 0.02, f"from {s}\nn={n}", transform=ax.transAxes, ha="right",
                va="bottom", fontsize=11, color=P.text)
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], marker="o", ls="-", color=P.accepted, label="selected region"),
               Line2D([], [], marker="o", ls="-", color=P.rejected, label="other brain region"),
               Line2D([], [], color=P.text, lw=0, label="dot = median, line = IQR")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False,
               bbox_to_anchor=(0.5, -0.01))
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    return fig


def figure_top_connections(tables, top=30, only=None):
    meta = tables["metadata"]
    conn = connection_table(tables, only)
    conn = conn[(conn["n_valid"] > 0) & (conn["median"] > 0)]
    if conn.empty:
        return not_available("No inter-regional connection with data.")
    rows = conn.sort_values("median", ascending=False).head(top).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(9.0, 0.36 * len(rows) + 1.8))
    for y, row in rows.iterrows():
        ax.plot([row["q25"], row["q75"]], [y, y], color="#6f6f6f", lw=1.6, zorder=2)
        ax.scatter([row["median"]], [y], s=90, color=rank_colour(row["median_rank"]),
                   edgecolor="#4d4d4d", linewidth=0.8, zorder=3)
        rank = f"rank {row['median_rank']:.0f}" if np.isfinite(row["median_rank"]) \
            else "not ranked"
        ax.text(1.01, y, rank, transform=ax.get_yaxis_transform(),
                ha="left", va="center", fontsize=10.5, color=P.text2)
    ax.set_yticks(range(len(rows)),
                  [f"{a} → {b}" for a, b in zip(rows["source"], rows["target"])])
    if only:
        for tick, (a, b) in zip(ax.get_yticklabels(), zip(rows["source"], rows["target"])):
            tick.set_fontweight("bold" if a == only else "normal")
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xscale("log")
    ax.set_xlabel(value_label(meta))
    ax.xaxis.grid(True, color=P.grid, lw=0.6)
    ax.set_axisbelow(True)
    ax.legend(handles=rank_legend_handles(), title="Target rank for the source "
              "(among all brain regions)", loc="upper center", bbox_to_anchor=(0.45, -0.16),
              ncol=5, frameon=False, handletextpad=0.3, columnspacing=1.2)
    fig.subplots_adjust(bottom=0.27)
    return fig
