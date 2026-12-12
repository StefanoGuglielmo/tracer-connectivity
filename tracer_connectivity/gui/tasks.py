"""Work done in background threads, so the window stays responsive and can cancel."""

import traceback

from PySide6.QtCore import QThread, Signal

from .. import figures, pipeline, report

FIGURES = -1     # on_progress marker: figure sets instead of experiments


class Task(QThread):
    message = Signal(str)
    progress = Signal(int, int, int, int)   # done, total, downloaded, to_download
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal(str)

    def __init__(self, function, *args, **kwargs):
        super().__init__()
        self.function, self.args, self.kwargs = function, args, kwargs

    def run(self):
        try:
            result = self.function(*self.args, log=self.message.emit,
                                   on_progress=self.progress.emit,
                                   should_stop=self.isInterruptionRequested, **self.kwargs)
            self.done.emit(result)
        except pipeline.Cancelled as error:
            self.cancelled.emit(str(error))
        except (ValueError, pipeline.LoadError, FileNotFoundError) as error:
            self.failed.emit(str(error))
        except Exception:  # unexpected: show the full traceback
            self.failed.emit(traceback.format_exc())


def open_session(cfg, log, **_):
    log("Opening the atlas cache and reading the structure ontology")
    session = pipeline.Session(cfg)
    catalogue = session.region_catalogue(cfg.excluded_types())
    return session, catalogue


def load_data(session, sources, targets, cfg, log, on_progress, should_stop):
    return pipeline.load(session, sources, targets, log=log, on_progress=on_progress,
                         should_stop=should_stop, cfg=cfg)


def analyse_and_save(loaded, cfg, thresholds, name, log, **_):
    run_log = pipeline.RunLog(log)
    results = pipeline.analyse(loaded, cfg, thresholds, log=run_log, name=name)
    out_dir = cfg.output_dir / name
    pipeline.save(results, out_dir, run_log.lines)
    report.write_summary(figures.load_run(out_dir), out_dir)
    log(f"Tables saved in {out_dir}")
    return out_dir


def draw_figures(tables, options, out_dir, per_region, log, on_progress, should_stop):
    sets = figures.render_all(
        tables, options, out_dir, per_region=per_region, log=log, should_stop=should_stop,
        on_progress=lambda done, total: on_progress(done, total, FIGURES, FIGURES))
    if should_stop():
        raise pipeline.Cancelled("Figure drawing cancelled; figures already saved are kept.")
    log(f"Figures saved in {out_dir} (PNG, SVG, PDF)")
    return sets


def inspect_figure(tables, options, only, number, path=None, **_):
    """Draw one figure: its own values for the customize panel and, with `path`, a preview
    at screen resolution with the per-figure settings (not saved in the run)."""
    from ..figures.customize import (apply_overrides, figure_facts, figure_settings,
                                     style_context)
    from ..figures.style import figure_options, plt
    plan = [p for p in figures.figure_plan(options, only) if p[1].split("_")[0] == number]
    if not plan:
        raise ValueError(f"{number} is not drawn for this selection")
    style = options.get("style")
    warnings = []
    with style_context(style), figure_options(options):
        fig = plan[0][2](tables)
        if fig is None:
            raise ValueError("nothing to draw")
        try:
            facts = figure_facts(fig)
            if path is not None:
                warnings = apply_overrides(fig, figure_settings(style, number), style)
                fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
        finally:
            plt.close(fig)
    return {"number": number, "facts": facts, "path": path, "warnings": warnings}
