"""Ipsilateral and contralateral projections (Fig12, Fig13), drawn only for runs made
with the ipsi/contra option."""

import textwrap

import numpy as np

from .matrices import draw_matrix, matrix_norm
from .style import (P, column_width, has_target_defined, jitter, kinds, log_floor, marker_legend,
                    median_label, plt, scatter, set_column_labels, sources_of,
                    value_label)



def _require(tables):
    if "ipsi_contra_cells" not in tables:
        raise ValueError("the run was made without the ipsi/contra option")


# Figure 12: ipsilateral and contralateral matrices, one colour scale
def figure_ipsi_contra_matrices(tables, scale="log"):
    _require(tables)
    meta = tables["metadata"]
    cells = tables["ipsi_contra_cells"]
    sources, targets = list(meta["sources"]), list(meta["targets"])
    shape = (len(sources), len(targets))
    ipsi, contra = np.full(shape, np.nan), np.full(shape, np.nan)
    is_self = np.zeros(shape, dtype=bool)
    for i, s in enumerate(sources):
        for j, t in enumerate(targets):
            cell = cells[(cells["source"] == s) & (cells["target"] == t)].iloc[0]
            ipsi[i, j], contra[i, j] = cell["ipsi_median"], cell["contra_median"]
            is_self[i, j] = s == t
    norm = matrix_norm(np.concatenate([np.where(is_self, np.nan, ipsi), contra]).ravel(),
                       scale)
    width = 1.15 * len(targets) + 2.2
    fig, axes = plt.subplots(1, 2, figsize=(2 * width + 1.2, 0.9 * len(sources) + 1.9))
    draw_matrix(axes[0], ipsi, is_self, norm, scale, sources, targets,
                blocked_text="injection\nsite")
    image = draw_matrix(axes[1], contra, np.zeros(shape, dtype=bool), norm, scale, sources,
                        targets)
    axes[0].set_title("Ipsilateral (injected hemisphere)", pad=34, color=P.text)
    axes[1].set_title("Contralateral", pad=34, color=P.text)
    axes[1].set_ylabel("")
    bar = fig.colorbar(image, ax=axes, fraction=0.03, pad=0.03)
    label = median_label(meta) + (" (log)" if scale == "log" else "")
    bar.set_label(textwrap.fill(label, 24))
    bar.outline.set_visible(False)
    return fig


def _columns(meta, only):
    return [(s, t) for s in sources_of(meta, only) for t in meta["targets"]]


# Figure 13: ipsi and contra values per experiment, and the laterality index
def figure_ipsi_contra(tables, scale="log", only=None):
    _require(tables)
    meta = tables["metadata"]
    values = tables["ipsi_contra_experiments"]
    cells = tables["ipsi_contra_cells"]
    columns = _columns(meta, only)
    log = scale == "log"
    valid = ("zero", "positive")
    numbers = np.concatenate([
        values.loc[values["ipsi_state"].isin(valid), "ipsi_value"].to_numpy(float),
        values.loc[values["contra_state"].isin(valid), "contra_value"].to_numpy(float)])
    if not len(numbers):
        raise ValueError("no ipsilateral or contralateral value")
    floor, y_of = log_floor(numbers, log)
    has_zero = bool((numbers == 0).any())

    fig, (top, bottom) = plt.subplots(
        2, 1, figsize=(column_width(len(columns), wide=1.0), 7.6), sharex=True,
        gridspec_kw={"height_ratios": [1.5, 1], "hspace": 0.12})
    labels = []
    for k, (s, t) in enumerate(columns):
        cell = cells[(cells["source"] == s) & (cells["target"] == t)].iloc[0]
        rows = values[(values["source"] == s) & (values["target"] == t)]
        is_self = s == t
        ipsi_ok = rows["ipsi_state"].isin(valid).to_numpy()
        contra_ok = rows["contra_state"].isin(valid).to_numpy()
        dx = jitter(len(rows), width=0.06, seed=k)
        x_i, x_c = k - 0.2 + dx, k + 0.2 + dx
        y_i = y_of(rows["ipsi_value"].fillna(0))
        y_c = y_of(rows["contra_value"].fillna(0))
        both = ipsi_ok & contra_ok
        for a, b, c, d in zip(x_i[both], x_c[both], y_i[both], y_c[both]):
            top.plot([a, b], [c, d], color=P.grid, lw=0.9, zorder=2)
        kind = kinds(rows)
        scatter(top, x_i[ipsi_ok], y_i[ipsi_ok], kind[ipsi_ok], P.accepted, size=34)
        scatter(top, x_c[contra_ok], y_c[contra_ok], kind[contra_ok], P.contra, size=34)
        for x, prefix, colour in ((k - 0.2, "ipsi", P.accepted), (k + 0.2, "contra", P.contra)):
            if int(cell[f"{prefix}_n"]):
                med, q25, q75 = (float(cell[f"{prefix}_{c}"]) for c in ("median", "q25", "q75"))
                top.plot([x, x], y_of([q25, q75]), color=P.text, lw=1.6, zorder=5)
                top.plot([x - 0.13, x + 0.13], y_of([med, med]), color=P.text, lw=2.6, zorder=6)
        if is_self:
            top.text(k - 0.2, 0.02, "inj.\nsite", ha="center", va="bottom", fontsize=9.5,
                     color=P.text2, transform=top.get_xaxis_transform())

        index = rows["laterality_index"].dropna().astype(float)
        if len(index):
            sub = rows.loc[index.index]
            scatter(bottom, k + jitter(len(index), width=0.18, seed=k), index, kinds(sub),
                    P.text2, size=30)
            med, q25, q75 = (float(cell[f"laterality_index_{c}"])
                             for c in ("median", "q25", "q75"))
            bottom.plot([k, k], [q25, q75], color=P.text, lw=1.6, zorder=5)
            bottom.plot([k - 0.25, k + 0.25], [med, med], color=P.text, lw=2.6, zorder=6)
        n = int(cell["contra_n"]) if is_self else int(cell["n_paired"])
        flag = " (low n)" if str(cell["low_n"]).lower() == "true" else ""
        labels.append(f"{s}\n→ {t}\nn={n}{flag}")
        if k:
            for ax in (top, bottom):
                ax.axvline(k - 0.5, color=P.grid, lw=0.8, zorder=1)

    if log:
        top.set_yscale("log")
        if has_zero:
            top.axhline(floor * 1.8, color=P.grid, lw=0.8, ls=":")
            ticks = [t for t in top.get_yticks() if t > floor * 2]
            top.set_yticks([floor] + ticks, ["0"] + [f"{t:g}" for t in ticks])
            top.set_ylim(floor / 1.6, None)
    else:
        top.set_ylim(bottom=0)
    top.set_ylabel(value_label(meta) + (" (log)" if log else ""))
    top.yaxis.grid(True, color=P.grid, lw=0.6)
    top.set_axisbelow(True)
    from matplotlib.lines import Line2D
    sides = [Line2D([], [], marker="s", ls="", color=P.accepted, label="ipsilateral"),
             Line2D([], [], marker="s", ls="", color=P.contra, label="contralateral")]
    marker_legend(top, extra=sides, target_defined=has_target_defined(tables))

    bottom.axhline(0, color=P.text2, lw=0.8, ls="--", zorder=1)
    bottom.set_ylim(-1.08, 1.08)
    bottom.set_yticks([-1, -0.5, 0, 0.5, 1])
    bottom.set_ylabel("Laterality index\n(contra - ipsi) / (contra + ipsi)")
    bottom.text(1.01, 0.97, "contralateral", transform=bottom.transAxes, va="top",
                fontsize=10.5, color=P.text2)
    bottom.text(1.01, 0.03, "ipsilateral", transform=bottom.transAxes, va="bottom",
                fontsize=10.5, color=P.text2)
    bottom.yaxis.grid(True, color=P.grid, lw=0.6)
    bottom.set_axisbelow(True)
    set_column_labels(bottom, labels)
    bottom.set_xlim(-0.6, len(columns) - 0.4)
    return fig
