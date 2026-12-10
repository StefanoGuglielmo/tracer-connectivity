"""Shared style and helpers.

In every figure filled circles are Cre lines, open circles wild type and triangles
target-defined experiments (only when included); blue is accepted, grey rejected.
Absent and NaN values are not drawn but counted in the panel text. On a log axis,
zeros are drawn in a separate band labelled "0".
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

BLUE = "#257de0"
GREY = "#8c8c8c"
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"
FORMATS = ("png", "svg", "pdf")

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 12, "axes.titlesize": 13, "axes.labelsize": 13,
    "xtick.labelsize": 11.5, "ytick.labelsize": 11.5, "legend.fontsize": 11.5,
    "axes.linewidth": 1.0, "xtick.major.width": 1.0, "ytick.major.width": 1.0,
    "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
    "svg.fonttype": "none", "pdf.fonttype": 42, "savefig.dpi": 300,
    "axes.unicode_minus": False,
})


DEFAULT_VALUE_LABEL = "Normalized projection volume"


def value_label(meta):
    return meta.get("value_label", DEFAULT_VALUE_LABEL)


MANY_COLUMNS = 12


def column_width(n_columns, wide=0.62):
    """Figure width in inches for a strip plot with n columns."""
    if n_columns > MANY_COLUMNS:
        return min(max(4.5, 0.34 * n_columns + 2.8), 34)
    return min(max(4.5, wide * n_columns + 2.8), 18)


def set_column_labels(ax, labels):
    """Two-line labels for few columns, one rotated line each for many."""
    if len(labels) > MANY_COLUMNS:
        ax.set_xticks(range(len(labels)), [l.replace("\n", "  ") for l in labels],
                      rotation=90, fontsize=10.5)
    else:
        ax.set_xticks(range(len(labels)), labels)


def sources_of(meta, only=None):
    return [only] if only else list(meta["sources"])


def save(fig, out_dir, name):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for fmt in FORMATS:
        path = out_dir / f"{name}.{fmt}"
        fig.savefig(path, bbox_inches="tight", facecolor="white")
        paths.append(path)
    plt.close(fig)
    return paths


def jitter(n, width=0.28, seed=0):
    rng = np.random.default_rng(seed)
    return rng.uniform(-width, width, n) if n > 1 else np.zeros(n)


def kinds(table):
    """'cre', 'wt' or 'td' (target-defined) for each row of an experiment table."""
    is_cre = table["is_cre"].astype(str).str.lower().eq("true").to_numpy()
    td = (table["experiment_type"].eq("target-defined").to_numpy()
          if "experiment_type" in table else np.zeros(len(table), bool))
    return np.where(td, "td", np.where(is_cre, "cre", "wt"))


def has_target_defined(tables):
    qc = tables["experiment_qc"]
    return "experiment_type" in qc and bool(qc["experiment_type"].eq("target-defined").any())


def scatter(ax, x, y, kind, color, size=42, zorder=3):
    kind = np.asarray(kind)
    x, y = np.asarray(x), np.asarray(y)
    cre, td = kind == "cre", kind == "td"
    wt = ~cre & ~td
    ax.scatter(x[cre], y[cre], s=size, color=color, edgecolor="white",
               linewidth=0.6, zorder=zorder)
    ax.scatter(x[wt], y[wt], s=size, facecolor="white", edgecolor=color,
               linewidth=1.3, zorder=zorder + 1)
    if td.any():
        ax.scatter(x[td], y[td], s=size * 1.1, marker="^", color=color, edgecolor="white",
                   linewidth=0.6, zorder=zorder)


def kind_handles(color=BLUE, prefix="", target_defined=False):
    from matplotlib.lines import Line2D
    handles = [
        Line2D([], [], marker="o", ls="", color=color, markeredgecolor="white",
               label=f"{prefix}Cre line"),
        Line2D([], [], marker="o", ls="", markerfacecolor="white", markeredgecolor=color,
               label=f"{prefix}wild-type")]
    if target_defined:
        handles.append(Line2D([], [], marker="^", ls="", color=color, markeredgecolor="white",
                              label=f"{prefix}target-defined"))
    return handles


def marker_legend(ax, extra=(), target_defined=False, **where):
    handles = [*kind_handles(target_defined=target_defined), *extra]
    where = where or {"loc": "upper left", "bbox_to_anchor": (1.0, 1.0)}
    ax.legend(handles=handles, frameon=False, borderaxespad=0.2, **where)


def not_available(message):
    fig, ax = plt.subplots(figsize=(5, 1.4))
    ax.axis("off")
    ax.text(0.5, 0.5, message, ha="center", va="center", color=TEXT2, wrap=True)
    return fig


def log_floor(values, log):
    """Zeros are drawn at `floor`, a quarter of the smallest positive value, on a
    log axis."""
    positive = values[values > 0]
    floor = positive.min() / 4 if (log and len(positive)) else 0.0

    def y_of(v):
        v = np.asarray(v, float)
        return np.where(v > 0, v, floor) if log else v

    return floor, y_of


def median_label(meta):
    label = value_label(meta)
    return "Median " + label[:1].lower() + label[1:]
