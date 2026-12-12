"""Figure customization: presentation only, never what is plotted.

A figure style has two parts:

- "global": colours, colour map, fonts, ticks and axes, used by every figure;
- "figures": settings for one figure, keyed by its number ("Fig2"), applied after the
  figure is drawn: title, axis labels, axis limits, tick spacing, tick label rotation,
  legend and size. The same settings apply to the figure in every region set.

Values, scale (log/linear), QC and sample sizes are not affected. Axis limits can hide
data, so apply_overrides() reports how many points fall outside them.
"""

import contextlib
import json
from copy import deepcopy
from pathlib import Path

import numpy as np
from matplotlib import font_manager
from matplotlib.collections import PathCollection
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.text import Text
from matplotlib.ticker import MultipleLocator

from .style import P, plt

STYLE_FILE = "figure_style.json"

# perceptually uniform colour maps, so the shading still follows the values
COLORMAPS = ("Blues", "Greens", "Purples", "Oranges", "Greys", "viridis", "cividis", "magma",
             "inferno", "plasma", "mako", "rocket")
FONTS = ("Arial", "Helvetica", "Inter", "DejaVu Sans", "Liberation Sans", "Times New Roman",
         "DejaVu Serif")
LEGEND_PLACES = ("auto", "hidden", "upper right", "upper left", "lower right", "lower left",
                 "outside right")

DEFAULT_GLOBAL = {
    "accepted": "#257de0", "rejected": "#8c8c8c", "contra": "#c2571a",
    "text": "#191919", "text2": "#666666", "grid": "#e6e6e6", "cmap": "Blues",
    "font": "Arial", "font_size": 12.0, "title_size": 13.0, "label_size": 13.0,
    "tick_size": 11.5, "legend_size": 11.5, "other_text_scale": 1.0,
    "axis_width": 1.0, "tick_direction": "out", "tick_length": 3.5, "tick_width": 1.0,
    "box": False, "marker_scale": 1.0, "cell_values": True,
}
DEFAULT_FIGURE = {
    "title": "", "xlabel": "", "ylabel": "",
    "xmin": None, "xmax": None, "ymin": None, "ymax": None,
    "xstep": None, "ystep": None, "xrotation": None,
    "legend": "auto", "width": None, "height": None,
}
_SCALAR_PALETTE = ("accepted", "rejected", "contra", "text", "text2", "grid", "cmap",
                   "marker_scale", "cell_values")


def default_style():
    return {"global": dict(DEFAULT_GLOBAL), "figures": {}}


def clean(style):
    """A complete style from a possibly partial or older one; unknown keys are dropped."""
    style = style or {}
    out = default_style()
    for key, value in (style.get("global") or {}).items():
        if key in DEFAULT_GLOBAL:
            out["global"][key] = value
    for number, settings in (style.get("figures") or {}).items():
        kept = {k: v for k, v in (settings or {}).items()
                if k in DEFAULT_FIGURE and v != DEFAULT_FIGURE[k]}
        if kept:
            out["figures"][str(number)] = kept
    return out


def is_default(style):
    style = clean(style)
    return style["global"] == DEFAULT_GLOBAL and not style["figures"]


def figure_settings(style, number):
    return {**DEFAULT_FIGURE, **clean(style)["figures"].get(number, {})}


def changed_settings(style):
    """Only the settings that differ from the defaults (what is worth saving)."""
    style = clean(style)
    out = {}
    glob = {k: v for k, v in style["global"].items() if v != DEFAULT_GLOBAL[k]}
    if glob:
        out["global"] = glob
    if style["figures"]:
        out["figures"] = style["figures"]
    return out


def save_style(style, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(changed_settings(style), handle, indent=2)
    return path


def load_style(path):
    with open(path, encoding="utf-8") as handle:
        return clean(json.load(handle))


def run_style(figures_dir):
    """The style saved with a run's figures (the default style if there is none)."""
    path = Path(figures_dir) / STYLE_FILE
    return load_style(path) if path.exists() else default_style()


def _register_bundled_fonts():
    folder = Path(__file__).resolve().parent.parent / "gui" / "assets" / "fonts"
    for path in folder.glob("Inter-*.ttf"):
        try:
            font_manager.fontManager.addfont(str(path))
        except Exception:      # a font that cannot be read only falls back to the default
            pass


_register_bundled_fonts()


@contextlib.contextmanager
def style_context(style):
    """Draw (and save) figures with this style; everything is restored afterwards."""
    glob = clean(style)["global"]
    old = {key: getattr(P, key) for key in _SCALAR_PALETTE}
    keys = {
        "font_size": ("font.size",), "title_size": ("axes.titlesize",),
        "label_size": ("axes.labelsize",), "tick_size": ("xtick.labelsize", "ytick.labelsize"),
        "legend_size": ("legend.fontsize", "legend.title_fontsize"),
        "axis_width": ("axes.linewidth",),
        "tick_width": ("xtick.major.width", "ytick.major.width"),
        "tick_length": ("xtick.major.size", "ytick.major.size"),
        "tick_direction": ("xtick.direction", "ytick.direction"),
        "text2": ("axes.edgecolor", "xtick.color", "ytick.color"),
        "text": ("axes.labelcolor",), "box": ("axes.spines.top", "axes.spines.right"),
    }
    rc = {}            # only what differs from the defaults: the default style changes nothing
    for key, names in keys.items():
        if glob[key] != DEFAULT_GLOBAL[key]:
            rc.update({name: glob[key] for name in names})
    if glob["font"] != DEFAULT_GLOBAL["font"]:
        rc["font.sans-serif"] = [glob["font"], "Arial", "Helvetica", "DejaVu Sans"]
        if "Serif" in glob["font"] or glob["font"] == "Times New Roman":
            rc["font.family"] = "serif"
            rc["font.serif"] = [glob["font"], "DejaVu Serif"]
    try:
        for key in _SCALAR_PALETTE:
            setattr(P, key, glob[key])
        with plt.rc_context(rc):
            yield
    finally:
        for key, value in old.items():
            setattr(P, key, value)


# ---- after drawing ----------------------------------------------------------------------

def _is_colorbar(ax):
    return getattr(ax, "_colorbar", None) is not None


def data_axes(fig):
    return [ax for ax in fig.axes if ax.axison and not _is_colorbar(ax)]


def _scale_other_text(fig, factor):
    if factor == 1:
        return
    skip = set()
    for ax in fig.axes:
        skip.update(ax.get_xticklabels() + ax.get_yticklabels())
        skip.update((ax.xaxis.label, ax.yaxis.label, ax.title, ax._left_title,
                     ax._right_title))
        if ax.get_legend():
            skip.update(ax.get_legend().get_texts())
    for legend in fig.legends:
        skip.update(legend.get_texts())
    for text in fig.findobj(Text):
        if text not in skip and text.get_text():
            text.set_fontsize(text.get_fontsize() * factor)


def _points(ax):
    """(x, y) of the drawn data points of an axis."""
    xy = []
    for artist in ax.collections:
        if isinstance(artist, PathCollection):
            offsets = np.asarray(artist.get_offsets(), float)
            if offsets.size:
                xy.append(offsets.reshape(-1, 2))
    for line in ax.lines:
        if isinstance(line, Line2D) and line.get_marker() not in (None, "None", "", " "):
            x, y = np.asarray(line.get_xdata(), float), np.asarray(line.get_ydata(), float)
            if x.size and x.size == y.size:
                xy.append(np.column_stack([x, y]))
    return np.vstack(xy) if xy else np.empty((0, 2))


def _hidden(ax, axis, low, high):
    points = _points(ax)
    if not len(points):
        return 0
    values = points[:, 0 if axis == "x" else 1]
    values = values[np.isfinite(values)]
    out = np.zeros(len(values), bool)
    if low is not None:
        out |= values < low
    if high is not None:
        out |= values > high
    return int(out.sum())


def _place_legend(legend, place):
    if place == "outside right":
        legend.set_loc("upper left")
        legend.set_bbox_to_anchor((1.02, 1.0), transform=legend.axes.transAxes
                                  if legend.axes else None)
    else:
        legend.set_loc(place)
        legend.set_bbox_to_anchor(None)


def apply_overrides(fig, settings, style=None):
    """Settings of one figure, applied to a drawn figure. Returns warnings."""
    glob = clean(style)["global"]
    settings = {**DEFAULT_FIGURE, **(settings or {})}
    warnings = []
    _scale_other_text(fig, float(glob.get("other_text_scale", 1.0)))
    axes = data_axes(fig)

    for key, getter, setter in (("xlabel", "get_xlabel", "set_xlabel"),
                                ("ylabel", "get_ylabel", "set_ylabel")):
        if settings[key]:
            labelled = [ax for ax in axes if getattr(ax, getter)()] or axes[:1]
            for ax in labelled:
                getattr(ax, setter)(settings[key])

    for axis in ("x", "y"):
        low, high = settings[f"{axis}min"], settings[f"{axis}max"]
        if low is None and high is None:
            continue
        hidden = 0
        for ax in axes:
            hidden += _hidden(ax, axis, low, high)
            current = ax.get_xlim() if axis == "x" else ax.get_ylim()
            lims = (current[0] if low is None else low, current[1] if high is None else high)
            if (ax.get_xscale() if axis == "x" else ax.get_yscale()) == "log" and min(lims) <= 0:
                warnings.append(f"{axis} limits must be above 0 on a log axis; not applied")
                continue
            (ax.set_xlim if axis == "x" else ax.set_ylim)(*lims)
        if hidden:
            warnings.append(f"{hidden} data point(s) lie outside the {axis} limits and are "
                            f"not shown")

    for axis in ("x", "y"):
        step = settings[f"{axis}step"]
        if not step:
            continue
        for ax in axes:
            target = ax.xaxis if axis == "x" else ax.yaxis
            if (ax.get_xscale() if axis == "x" else ax.get_yscale()) != "linear":
                warnings.append(f"{axis} tick spacing applies to linear axes only")
                break
            if target.get_major_formatter().__class__.__name__ == "FixedFormatter":
                warnings.append(f"{axis} axis has named ticks; tick spacing not applied")
                break
            target.set_major_locator(MultipleLocator(float(step)))

    if settings["xrotation"] is not None:
        for ax in axes:
            for label in ax.get_xticklabels():
                label.set_rotation(float(settings["xrotation"]))
                label.set_ha("right" if 0 < float(settings["xrotation"]) < 90 else "center")

    if settings["legend"] == "hidden":
        for legend in fig.findobj(Legend):
            legend.set_visible(False)
    elif settings["legend"] not in ("auto", None):
        for ax in fig.axes:          # figure-level legends (below the panels) stay in place
            if ax.get_legend():
                _place_legend(ax.get_legend(), settings["legend"])

    width, height = settings["width"], settings["height"]
    if width or height:
        current = fig.get_size_inches()
        fig.set_size_inches(float(width or current[0]), float(height or current[1]))
    if settings["title"]:
        _add_title(fig, settings["title"])
    return list(dict.fromkeys(warnings))


def _add_title(fig, title):
    """Title above everything already drawn (column headers, top axis labels)."""
    renderer = fig.canvas.get_renderer()
    top = fig.get_tightbbox(renderer).y1 / fig.get_size_inches()[1]
    left = min(ax.get_position().x0 for ax in data_axes(fig)) if data_axes(fig) else 0.5
    right = max(ax.get_position().x1 for ax in data_axes(fig)) if data_axes(fig) else 0.5
    fig.text((left + right) / 2, top + 0.02, title, ha="center", va="bottom",
             fontsize=plt.rcParams["axes.titlesize"] * 1.1, color=P.text,
             fontweight="semibold")


def copy_style(style):
    return deepcopy(clean(style))


# ---- what a figure looks like without per-figure settings ---------------------------------

def _round(value):
    return float(f"{value:.4g}")


def _named(ax, axis):
    """Whether an axis shows named categories (regions) instead of numbers."""
    labels = [t.get_text().replace("\u2212", "-") for t in
              (ax.get_xticklabels() if axis == "x" else ax.get_yticklabels())]
    labels = [text for text in labels if text]
    if not labels:
        return False
    for text in labels:
        try:
            float(text.replace("$", "").replace("{", "").replace("}", "").replace("^", "e"))
        except ValueError:
            return not text.startswith("$")      # log tick labels such as $10^{-2}$
    return False


def _tick_step(ax, axis):
    target = ax.xaxis if axis == "x" else ax.yaxis
    scale = ax.get_xscale() if axis == "x" else ax.get_yscale()
    if _named(ax, axis):
        return None, "categories"
    if scale != "linear":
        return None, f"{scale} axis"
    lims = sorted(ax.get_xlim() if axis == "x" else ax.get_ylim())
    ticks = [t for t in target.get_majorticklocs() if lims[0] - 1e-9 <= t <= lims[1] + 1e-9]
    if len(ticks) < 2:
        return None, ""
    return _round(float(np.median(np.diff(ticks)))), ""


def figure_facts(fig):
    """The figure's own title, labels, limits, tick spacing, rotation and size, as drawn
    before any per-figure setting; shown in the customize panel."""
    axes = data_axes(fig)
    facts = {"title": "", "xlabel": "", "ylabel": "", "legend": "auto",
             "width": _round(fig.get_size_inches()[0]),
             "height": _round(fig.get_size_inches()[1]), "notes": {}}
    if not axes:
        return facts
    ax = axes[0]
    if len(axes) == 1:
        facts["title"] = ax.get_title()
    elif getattr(fig, "_suptitle", None) is not None:
        facts["title"] = fig._suptitle.get_text()
    facts["xlabel"] = next((a.get_xlabel() for a in axes if a.get_xlabel()), "")
    facts["ylabel"] = next((a.get_ylabel() for a in axes if a.get_ylabel()), "")
    for axis in ("x", "y"):
        low, high = ax.get_xlim() if axis == "x" else ax.get_ylim()
        if any(_named(a, axis) for a in axes):   # shared axes: labels on another panel
            facts[f"{axis}step"], note = None, "categories"
        else:
            facts[f"{axis}step"], note = _tick_step(ax, axis)
        facts["notes"][f"{axis}step"] = note
        if note == "categories":                 # limits of named categories: not numbers
            facts[f"{axis}min"] = facts[f"{axis}max"] = None
            facts["notes"][f"{axis}min"] = facts["notes"][f"{axis}max"] = note
        else:
            facts[f"{axis}min"], facts[f"{axis}max"] = _round(low), _round(high)
    labels = [label for label in ax.get_xticklabels() if label.get_text()]
    facts["xrotation"] = int(round(labels[0].get_rotation())) % 360 if labels else 0
    if facts["xrotation"] > 90:
        facts["xrotation"] = 0
    return facts
