"""Coronal atlas sections: injection sites (Fig8) and projection map (Fig9), right
hemisphere, with left-hemisphere injections mirrored."""

import numpy as np

from .style import (P, has_target_defined, kind_handles, kinds, median_label, not_available, plt,
                    scatter, sources_of)

DEFAULT_MIDLINE_UM = 5700.0  # CCFv3; used for runs saved without midline_um
REGION_FILL = "#cce3fd"
SOURCE_FILL = "#d4d4d4"


def _right_hemisphere(z_um, midline_um=DEFAULT_MIDLINE_UM):
    z = np.asarray(z_um, float)
    if not np.isfinite(midline_um):
        return z
    return np.where(z < midline_um, 2 * midline_um - z, z)

def _atlas(tables):
    arrays = tables.get("anatomy")
    if arrays is None or "coronal_units" not in arrays:
        return None
    names = [str(n) for n in arrays["unit_names"]]
    return {"units": arrays["coronal_units"], "ap": arrays["coronal_ap_um"],
            "names": names, "index": {n: k + 1 for k, n in enumerate(names)},
            "res": float(arrays["voxel_um"]), "ml0": float(arrays["ml_offset_um"]),
            "midline": float(arrays["midline_um"]) if "midline_um" in arrays
            else DEFAULT_MIDLINE_UM,
            "cache": {}}


def _unit_ap(atlas, name):
    """Voxel-weighted mean AP position (um) of a unit."""
    k = atlas["index"][name]
    counts = (atlas["units"] == k).sum(axis=(1, 2))
    return float((counts * atlas["ap"]).sum() / counts.sum()) if counts.sum() else np.nan


def _nearest_plane(atlas, ap_um):
    return int(np.argmin(np.abs(atlas["ap"] - ap_um)))


def _polygons(mask, res, ml0):
    """Smoothed outlines (mm) of a binary mask."""
    from scipy import ndimage
    from skimage import measure

    rows, cols = np.nonzero(mask)
    if not len(rows):
        return []
    m = 4                                     # work only around the region (much faster)
    r0, c0 = max(rows.min() - m, 0), max(cols.min() - m, 0)
    crop = mask[r0:rows.max() + m + 1, c0:cols.max() + m + 1].astype(float)
    padded = np.pad(ndimage.gaussian_filter(crop, sigma=0.9), 1)
    out = []
    for c in measure.find_contours(padded, 0.5):
        if len(c) < 4:
            continue
        x = ml0 / 1000 + (c[:, 1] - 1 + c0 + 0.5) * res / 1000
        y = (c[:, 0] - 1 + r0 + 0.5) * res / 1000
        out.append(np.c_[x, y])
    return out


def _coronal(ax, atlas, plane, fills=None, outline=(), labels=(), scale_bar=True):
    """One section as smoothed regions. fills: {unit index: colour}; outline: unit
    indices with a dark edge; labels: unit names placed outside the section."""
    from matplotlib.patches import Polygon

    units = atlas["units"][plane]
    res, ml0 = atlas["res"], atlas["ml0"]
    fills = fills or {}
    cache = atlas["cache"]

    def polys(k):
        key = (plane, k)
        if key not in cache:
            cache[key] = _polygons(units > 0 if k == 0 else units == k, res, ml0)
        return cache[key]

    for poly in polys(0):
        ax.add_patch(Polygon(poly, closed=True, fc="#f6f6f6", ec="#9a9a9a", lw=0.8, zorder=1))
    present, counts = np.unique(units[units > 0], return_counts=True)
    for k in present[np.argsort(-counts)]:          # large regions first, small on top
        colour = fills.get(int(k))
        for poly in polys(int(k)):
            ax.add_patch(Polygon(poly, closed=True, fc=colour if colour is not None else "none",
                                 ec="#b4b4b4", lw=0.45, zorder=2))
    for k in outline:
        if (units == k).any():
            for poly in polys(int(k)):
                ax.add_patch(Polygon(poly, closed=True, fc="none", ec=P.text, lw=1.4, zorder=4))

    rows, cols = np.nonzero(units > 0)
    if not len(rows):
        ax.axis("off")
        return
    x_right = ml0 / 1000 + (cols.max() + 1) * res / 1000
    y_top, y_bottom = rows.min() * res / 1000, (rows.max() + 1) * res / 1000
    spots = []
    for name in labels:
        k = atlas["index"].get(name)
        mask = units == k if k else None
        if mask is not None and mask.any():
            r, c = np.nonzero(mask)
            spots.append((name, ml0 / 1000 + (np.median(c) + 0.5) * res / 1000,
                          (np.median(r) + 0.5) * res / 1000))
    spots.sort(key=lambda t: t[2])
    gap = 0.38
    placed = []
    for name, x, y in spots:
        ty = max(y, placed[-1] + gap) if placed else y
        placed.append(ty)
        ax.annotate(name, xy=(x, y), xytext=(x_right + 0.45, ty), fontsize=10.5, color=P.text,
                    ha="left", va="center", zorder=6,
                    arrowprops=dict(arrowstyle="-", color=P.text, lw=0.8, shrinkA=2, shrinkB=0))
    label_room = 1.6 if spots else 0.3
    ax.set_xlim(ml0 / 1000 - 0.1, x_right + label_room)
    ax.set_ylim(max(y_bottom, placed[-1] if placed else 0) + 0.35, y_top - 0.3)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.text(0.0, 0.0, f"AP {atlas['ap'][plane] / 1000:.1f} mm", transform=ax.transAxes,
            fontsize=10, color=P.text2, ha="left", va="bottom")
    if scale_bar:
        x1 = x_right
        y0 = y_bottom + 0.2
        ax.plot([x1 - 1.0, x1], [y0, y0], color=P.text, lw=2.5, solid_capstyle="butt", zorder=7)
        ax.text(x1 - 0.5, y0 - 0.06, "1 mm", ha="center", va="bottom", fontsize=9, color=P.text)


def figure_injection_coronal(tables, sections=3, only=None):
    atlas = _atlas(tables)
    if atlas is None:
        return not_available("Atlas sections not available: injection map skipped.")
    meta = tables["metadata"]
    qc = tables["experiment_qc"]
    sources = sources_of(meta, only)
    names = dict.fromkeys(list(meta["sources"]) + list(meta["targets"]))
    selected = [atlas["index"][n] for n in names if n in atlas["index"]]
    fig, axes = plt.subplots(len(sources), sections,
                             figsize=(4.6 * sections, 4.0 * len(sources)), squeeze=False)
    for i, s in enumerate(sources):
        rows = qc[qc["primary_region"] == s]
        ap = rows["injection_x"].to_numpy(float)
        if len(ap):
            wanted = np.quantile(ap, np.linspace(0.15, 0.85, sections)) if sections > 1 \
                else [np.median(ap)]
        else:
            wanted = [_unit_ap(atlas, s)] * sections
        planes = [_nearest_plane(atlas, a) for a in wanted]
        nearest = np.argmin(np.abs(ap[:, None] - atlas["ap"][planes][None, :]), axis=1) \
            if len(ap) else np.array([], int)
        ok = rows["accepted"].astype(str).str.lower().eq("true").to_numpy()
        ml = _right_hemisphere(rows["injection_z"].to_numpy(float), atlas["midline"]) / 1000
        dv = rows["injection_y"].to_numpy(float) / 1000
        kind = kinds(rows)
        k_source = atlas["index"].get(s)
        for j, plane in enumerate(planes):
            ax = axes[i, j]
            _coronal(ax, atlas, plane, fills={k_source: REGION_FILL} if k_source else None,
                     outline=selected, labels=[s] if j == 0 else (),
                     scale_bar=(i == 0 and j == sections - 1))
            here = nearest == j
            scatter(ax, ml[here & ~ok], dv[here & ~ok], kind[here & ~ok], P.rejected, size=30,
                    zorder=8)
            scatter(ax, ml[here & ok], dv[here & ok], kind[here & ok], P.accepted, size=38,
                    zorder=8)
        axes[i, 0].text(-0.02, 0.5, f"{s}\n{ok.sum()} of {len(rows)}\naccepted",
                        transform=axes[i, 0].transAxes, ha="right", va="center", fontsize=11,
                        color=P.text)
    from matplotlib.lines import Line2D
    handles = kind_handles(prefix="accepted, ", target_defined=has_target_defined(tables)) + [
        Line2D([], [], marker="o", ls="", color=P.rejected, markeredgecolor="white",
               label="rejected")]
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), frameon=False,
               bbox_to_anchor=(0.5, -0.01))
    fig.tight_layout(rect=(0.06, 0.04, 1, 1))
    return fig


def figure_projection_map(tables, max_sections=6, scale="log", only=None):
    """Each region coloured by the median projection value from each source (same
    QC as the target profile). The injected region is grey; selected regions are
    outlined and labelled."""
    from matplotlib.colors import LogNorm, Normalize

    atlas = _atlas(tables)
    if atlas is None:
        return not_available("Atlas sections not available: projection map skipped.")
    meta = tables["metadata"]
    prof = tables["target_profile"]
    sources = sources_of(meta, only)
    selected_names = list(dict.fromkeys(list(meta["sources"]) + list(meta["targets"])))
    selected = [atlas["index"][n] for n in selected_names if n in atlas["index"]]
    usable = prof[prof["median"] > 0]
    if usable.empty:
        return not_available("No projection values to map.")
    log = scale == "log"
    # lower limit at the 5th percentile so a few near-zero values do not wash out
    # the scale; smaller values get the lightest colour (arrow on the colour bar)
    low = max(float(np.quantile(usable["median"], 0.05)), usable["median"].max() * 1e-4)
    norm = (LogNorm(low, usable["median"].max()) if log
            else Normalize(0, usable["median"].max()))
    cmap = P.colormap()

    rows_planes = []
    for s in sources:
        aps = [_unit_ap(atlas, n) for n in [s] + [n for n in selected_names if n != s]]
        planes = sorted({_nearest_plane(atlas, a) for a in aps if np.isfinite(a)})
        has_brain = (atlas["units"] > 0).any(axis=(1, 2))
        if len(planes) < 4 and planes:
            lo, hi = min(planes), max(planes)
            lo, hi = max(lo - 10, 0), min(hi + 10, len(atlas["ap"]) - 1)
            planes = sorted(set(planes) | set(np.linspace(lo, hi, 4).round().astype(int)))
        planes = [p for p in planes if has_brain[p]]
        if len(planes) > max_sections:
            keep = np.linspace(0, len(planes) - 1, max_sections).round().astype(int)
            planes = [planes[k] for k in sorted(set(keep))]
        rows_planes.append(planes)
    ncols = max(len(p) for p in rows_planes)
    fig, axes = plt.subplots(len(sources), ncols, figsize=(4.4 * ncols + 1.2, 3.9 * len(sources)),
                             squeeze=False)
    for i, (s, planes) in enumerate(zip(sources, rows_planes)):
        values = usable[usable["source"] == s].set_index("target")["median"]
        fills = {atlas["index"][t]: cmap(0.12 + 0.88 * float(np.clip(norm(v), 0, 1)))
                 for t, v in values.items() if t in atlas["index"]}
        if s in atlas["index"]:
            fills[atlas["index"][s]] = SOURCE_FILL
        for j in range(ncols):
            ax = axes[i, j]
            if j >= len(planes):
                ax.axis("off")
                continue
            _coronal(ax, atlas, planes[j], fills=fills, outline=selected,
                     labels=selected_names, scale_bar=(i == 0 and j == len(planes) - 1))
        axes[i, 0].text(-0.02, 0.5, f"from {s}", transform=axes[i, 0].transAxes, ha="right",
                        va="center", fontsize=12, color=P.text)
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    fig.tight_layout(rect=(0.05, 0, 0.92, 1))
    cax = fig.add_axes([0.935, 0.25, 0.015, 0.5])
    bar = fig.colorbar(sm, cax=cax, extend="min" if log else "neither")
    bar.set_label(median_label(meta) + (" (log)" if log else ""))
    bar.outline.set_visible(False)
    return fig
