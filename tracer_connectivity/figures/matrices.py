"""Median strength matrix (Fig4) and connection summary (Fig10)."""

import textwrap

import numpy as np

from .style import (P, median_label, not_available, plt)

def matrix_norm(values, scale):
    from matplotlib.colors import LogNorm, Normalize

    finite = values[np.isfinite(values) & (values > 0 if scale == "log" else True)]
    if scale == "log" and len(finite):
        return LogNorm(vmin=finite.min(), vmax=finite.max())
    return Normalize(vmin=0, vmax=finite.max() if len(finite) else 1)


def _dark(cmap, level):
    """Whether a cell is dark enough for white text (Blues keeps its original rule)."""
    if P.cmap == "Blues":
        return level > 0.6
    r, g, b, _ = cmap(float(np.clip(level, 0, 1)))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.5


def draw_matrix(ax, values, blocked, norm, scale, rows, columns, blocked_text=""):
    """Cells coloured by value with the value written in them; blocked cells grey."""
    cmap = P.colormap().copy()
    cmap.set_bad("white")
    scaled = np.where(blocked, np.nan, values)
    shown = np.ma.masked_invalid(np.where(scaled > 0, scaled, np.nan) if scale == "log" else scaled)
    image = ax.imshow(shown, cmap=cmap, norm=norm, aspect="auto")
    for i in range(len(rows)):
        for j in range(len(columns)):
            if blocked[i, j]:
                ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, facecolor="#e6e6e6",
                                           edgecolor="white", lw=1.5, zorder=2))
                if blocked_text:
                    ax.text(j, i, blocked_text, ha="center", va="center", fontsize=10,
                            color=P.text2, zorder=3)
                continue
            value = values[i, j]
            text = "no data" if not np.isfinite(value) else f"{value:.3g}"
            colour = P.text
            if np.isfinite(value) and value > 0:
                colour = "white" if _dark(cmap, norm(value)) else P.text
            if np.isfinite(value) and not P.cell_values:
                text = ""                # "no data" stays visible: missing is not zero
            ax.text(j, i, text, ha="center", va="center", fontsize=12, color=colour, zorder=3)
            ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False,
                                       edgecolor="white", lw=1.5, zorder=2))
    ax.set_xticks(range(len(columns)), columns)
    ax.set_yticks(range(len(rows)), rows)
    ax.xaxis.tick_top()
    ax.xaxis.set_label_position("top")
    ax.set_xlabel("Target region")
    ax.set_ylabel("Source region")
    ax.tick_params(length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    return image


# Figure 4: connectivity matrix of medians
def figure_matrix(tables, scale="log"):
    meta = tables["metadata"]
    connections = tables["strength_cells"]
    sources, targets = list(meta["sources"]), list(meta["targets"])
    med = np.full((len(sources), len(targets)), np.nan)
    is_self = np.zeros_like(med, dtype=bool)
    for i, s in enumerate(sources):
        for j, t in enumerate(targets):
            conn = connections[(connections["source"] == s) & (connections["target"] == t)].iloc[0]
            med[i, j], is_self[i, j] = conn["median"], s == t

    norm = matrix_norm(np.where(is_self, np.nan, med), scale)
    fig, ax = plt.subplots(figsize=(1.15 * len(targets) + 3.0, 0.9 * len(sources) + 1.5))
    image = draw_matrix(ax, med, is_self, norm, scale, sources, targets)
    bar = fig.colorbar(image, ax=ax, fraction=0.05, pad=0.03)
    label = median_label(meta) + (" (log)" if scale == "log" else "")
    # a short matrix is not as tall as the label: wrap it (as in Fig12) so it is not cut
    bar.set_label(textwrap.fill(label, 24) if len(sources) <= 3 else label)
    bar.outline.set_visible(False)
    return fig


RANK_CLASSES = [(1, 5, "rank 1-5"), (6, 10, "rank 6-10"), (11, 25, "rank 11-25"),
                (26, 50, "rank 26-50"), (51, np.inf, "rank > 50")]
RANK_SHADES = [0.98, 0.80, 0.62, 0.44, 0.24]


def rank_colour(median_rank):
    """Colour class of the median rank of the target among all regions for the source."""
    if not np.isfinite(median_rank):
        return "white"
    cmap = P.colormap()
    for (lo, hi, _), shade in zip(RANK_CLASSES, RANK_SHADES):
        if lo <= np.ceil(median_rank) <= hi:
            return cmap(shade)
    return cmap(RANK_SHADES[-1])


def rank_legend_handles():
    from matplotlib.lines import Line2D
    cmap = P.colormap()
    return [Line2D([], [], marker="o", ls="", markersize=10, markerfacecolor=cmap(shade),
                   markeredgecolor="#6f6f6f", label=label)
            for (_, _, label), shade in zip(RANK_CLASSES, RANK_SHADES)]


def connection_table(tables, only=None):
    strength_cells = tables["strength_cells"]
    ranks = tables["rank_cells"].set_index(["source", "target"])
    rows = strength_cells[strength_cells["source"] != strength_cells["target"]].copy()
    if only:
        rows = rows[(rows["source"] == only) | (rows["target"] == only)]
    rows["median_rank"] = [ranks.loc[(a, b), "median_rank"] if (a, b) in ranks.index
                           else np.nan for a, b in zip(rows["source"], rows["target"])]
    return rows


def figure_connection_summary(tables, scale="log"):
    """Dot size = median strength; colour = median rank of the target among all
    brain regions for that source."""
    from matplotlib.colors import LogNorm, Normalize
    from matplotlib.lines import Line2D

    meta = tables["metadata"]
    sources, targets = list(meta["sources"]), list(meta["targets"])
    conn = connection_table(tables)
    valid = conn[(conn["n_valid"] > 0) & (conn["median"] > 0)]
    if valid.empty:
        return not_available("No inter-regional connection with data.")
    values = valid["median"].to_numpy(float)
    log = scale == "log" and values.min() < values.max()
    norm = LogNorm(values.min(), values.max()) if log else Normalize(0, values.max())

    def size(v):
        return 25 + 520 * float(np.clip(norm(v), 0, 1))

    fig, ax = plt.subplots(figsize=(0.62 * len(targets) + 4.2, 0.55 * len(sources) + 2.0))
    lookup = conn.set_index(["source", "target"])
    for i, s in enumerate(sources):
        for j, t in enumerate(targets):
            if s == t:
                ax.scatter([j], [i], marker="x", s=30, color="#bdbdbd", linewidths=1.2)
                continue
            if (s, t) not in lookup.index:
                continue
            row = lookup.loc[(s, t)]
            if row["n_valid"] == 0 or not row["median"] > 0:
                ax.text(j, i, "-", ha="center", va="center", color=P.text2, fontsize=11)
                continue
            ax.scatter([j], [i], s=size(row["median"]), color=rank_colour(row["median_rank"]),
                       edgecolor="#6f6f6f", linewidth=0.6, zorder=3)
    rotate = len(targets) > 8
    ax.set_xticks(range(len(targets)), targets, rotation=45 if rotate else 0,
                  ha="right" if rotate else "center")
    ax.set_yticks(range(len(sources)), sources)
    ax.set_xlim(-0.6, len(targets) - 0.4)
    ax.set_ylim(len(sources) - 0.5, -0.5)
    ax.set_xlabel("Target region")
    ax.set_ylabel("Source region")
    ax.grid(True, color=P.grid, lw=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    refs = ([values.min(), float(np.sqrt(values.min() * values.max())), values.max()] if log
            else [values.min(), (values.min() + values.max()) / 2, values.max()])
    size_handles = [Line2D([], [], marker="o", ls="", markersize=np.sqrt(size(v)),
                           markerfacecolor="#d9d9d9", markeredgecolor="#6f6f6f",
                           label=f"{v:.3g}") for v in refs]
    first = ax.legend(handles=size_handles, title="Median strength", loc="upper left",
                      bbox_to_anchor=(1.02, 1.0), frameon=False, labelspacing=1.3,
                      borderpad=0.8)
    ax.add_artist(first)
    # stack the rank legend under the size legend (measured after drawing), so the two
    # never overlap however few source rows the matrix has
    fig.canvas.draw()
    below = first.get_window_extent().transformed(ax.transAxes.inverted()).y0
    ax.legend(handles=rank_legend_handles(), title="Target rank for the source\n"
              "(among all brain regions)", loc="upper left",
              bbox_to_anchor=(1.02, below - 0.02), frameon=False)
    return fig
