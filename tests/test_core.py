"""Tests on the synthetic atlas (no AllenSDK or network needed)."""

import json
import tempfile
from pathlib import Path

import numpy as np
import pytest

from tracer_connectivity import (figures, ipsi_contra, measurements, pipeline, provenance,
                                 regions, report)
from tracer_connectivity.config import Config, RunSpec, check_run_name

from synthetic_atlas import SyntheticAtlas


def _session(tmp=None):
    cfg = Config(output_dir=tmp or tempfile.mkdtemp())
    return pipeline.Session(cfg, atlas=SyntheticAtlas(cfg))


def test_ontology_partition_and_exclusion():
    onto = _session().ontology
    assert onto.partition_ids() == {10, 21, 22, 30, 40}          # fiber tracts removed
    assert onto.is_excluded(99) and not onto.is_excluded(10)
    assert onto.descendants(20) == {20, 21, 22}
    assert onto.lookup("b1") == 21 and onto.lookup("30") == 30
    assert 41 not in onto.selectable_ids() and 20 in onto.selectable_ids()


def test_region_parsing_and_validation():
    onto = _session().ontology
    r = regions.parse("G=A+C", onto)
    assert r.name == "G" and r.ids == (10, 30) and r.is_group
    assert regions.parse("B", onto).ids == (20,)
    with pytest.raises(ValueError, match="overlap"):
        regions.resolve(["B", "B1"], None, onto)
    with pytest.raises(ValueError, match="finer than the analysis level"):
        regions.resolve(["D1"], None, onto)
    with pytest.raises(ValueError, match="excluded"):
        regions.resolve(["fiber"], None, onto)
    with pytest.raises(ValueError, match="overlap each other"):
        regions.resolve(["X=A+A"], None, onto)
    with pytest.raises(ValueError, match="clash"):
        regions.resolve(["C=A"], None, onto)
    with pytest.raises(ValueError, match="Unknown"):
        regions.resolve(["Q"], None, onto)
    with pytest.raises(ValueError, match="at least one source"):
        regions.resolve([], None, onto)
    sources, targets = regions.resolve(["A", "C"], ["B", "G=D"], onto)
    assert [t.name for t in targets] == ["B", "G"]


def test_pool_units_cover_partition_once():
    onto = _session().ontology
    sources, targets = regions.resolve(["A", "B"], ["C"], onto)
    units = regions.pool_units(sources, targets, onto)
    names = [u.name for u in units]
    assert names == ["A", "B", "C", "D"]                          # B1+B2 merged into B
    covered = [sid for u in units for sid in u.ids]
    assert len(covered) == len(set(covered))


def reference_projection_value(values, region):
    """Straightforward per-experiment version of measurements.unit_table."""
    if any(sid not in values.index for sid in region.ids):
        return np.nan, "absent"
    member_values = [values[sid] for sid in region.ids]
    if any(np.isnan(v) for v in member_values):
        return np.nan, "NaN"
    total = float(sum(member_values))
    return total, ("zero" if total == 0 else "positive")


def test_unit_table_matches_reference_implementation():
    session = _session()
    onto = session.ontology
    sources, targets = regions.resolve(["A", "G=B1+C"], None, onto)
    units = regions.pool_units(sources, targets, onto)
    unionizes = session.atlas._unionizes
    ids = sorted(unionizes["experiment_id"].unique())
    table = measurements.unit_table(unionizes, ids, units, "normalized_projection_volume")
    proj = unionizes[~unionizes["is_injection"]]
    for eid in ids:
        values = proj[proj["experiment_id"] == eid].set_index("structure_id")[
            "normalized_projection_volume"]
        for unit in units:
            ref_value, ref_state = reference_projection_value(values, unit)
            value, state = table.get(eid, unit.name)
            assert state == ref_state, (eid, unit.name, state, ref_state)
            assert (np.isnan(value) and np.isnan(ref_value)) or value == ref_value
    assert table.get(1001, "G")[1] == "absent"      # group with an absent member (C)
    assert table.get(1002, "G")[1] == "NaN"         # group with a NaN member (B1)
    assert table.get(1004, "A") == (0.0, "zero")


def _run(session, sources, targets=None, thresholds=None, name="t"):
    results = pipeline.run(session, sources, targets, thresholds=thresholds, name=name)
    out = pipeline.save(results, session.cfg.output_dir / name, ["test"])
    return results, out


def test_qc_decisions_and_spill():
    session = _session()
    results, _ = _run(session, ["A", "B"], ["A", "B", "C"])
    qc = results["experiment_qc"].set_index("experiment_id")
    assert bool(qc.at[1001, "accepted"]) and bool(qc.at[1002, "accepted"])
    assert not qc.at[1003, "accepted"] and qc.at[1003, "qc_reason"] == "below threshold"
    # B1 (0.96) + B2 (0.04) = 1.0 in region B: accepted as B
    assert qc.at[1004, "source"] == "B" and qc.at[1006, "source"] == "B"
    pairs = results["pair_qc"]
    spill = pairs[(pairs["experiment_id"] == 1002) & (pairs["target"] == "C")]
    assert not spill["included"].iloc[0]
    cells = results["strength_cells"].set_index(["source", "target"])
    assert cells.at[("A", "C"), "n_absent"] == 1          # 1001 has no C record
    assert cells.at[("A", "C"), "n_valid"] == 0           # 1002 excluded by spill
    assert cells.at[("B", "A"), "n_zero"] == 1            # zero kept as a value
    meta = results["metadata"]
    assert meta["rank_pool_size"] == 4 and meta["sources_without_data"] == []


def test_rank_definition():
    session = _session()
    results, _ = _run(session, ["A"], ["A", "B", "C", "D"])
    ranks = results["rank_experiments"]
    row = ranks[(ranks["experiment_id"] == 1001) & (ranks["target"] == "D")].iloc[0]
    proj = session.atlas._unionizes
    p = proj[(~proj["is_injection"]) & (proj["experiment_id"] == 1001)].set_index(
        "structure_id")["normalized_projection_volume"]
    d = p[40]
    others = [p[21] + p[22], d]                # A removed (source), C absent
    expected = 1 + sum(v > d for v in others)
    assert row["rank"] == expected and row["pool_size"] == 3
    # 1001 has 1% of its injection in B1: excluded from A -> B (spill), still ranked for D
    assert ranks[(ranks["experiment_id"] == 1001) & (ranks["target"] == "B")].empty
    assert row["n_unusable_units"] == 1        # C absent


def test_zero_accepted_experiments_does_not_crash():
    session = _session()
    results, out = _run(session, ["A"], None, thresholds={"A": 1.0}, name="zero")
    assert results["metadata"]["sources_without_data"] == ["A"]
    assert results["strength_cells"]["n_cohort"].sum() == 0
    tables = figures.load_run(out)
    sets = figures.render_all(tables, {}, out / "figures", per_region=True, log=lambda m: None)
    assert "A" not in sets
    report.write_summary(tables, out)


def test_threshold_preview_and_region_threshold():
    session = _session()
    loaded = pipeline.load(session, ["A", "C"], None)
    preview = pipeline.threshold_preview(loaded, session.cfg).set_index("region")
    assert preview.at["C", "n_accepted"] == 0 and preview.at["C", "n_experiments"] == 2
    results = pipeline.analyse(loaded, session.cfg, {"C": 0.5})
    qc = results["experiment_qc"].set_index("experiment_id")
    assert qc.at[1008, "accepted"] and qc.at[1008, "qc_threshold"] == 0.5
    assert results["metadata"]["spec"]["region_thresholds"] == {"C": 0.5}


def test_save_load_figures_and_report():
    with tempfile.TemporaryDirectory() as tmp:
        session = _session(tmp)
        _, out = _run(session, ["A", "B"], ["A", "B", "G=C+D"], name="full")
        assert (out / "run_log.txt").exists()
        tables = figures.load_run(out)
        logs = []
        sets = figures.render_all(tables, {"scale": "linear", "self": True}, out / "figures",
                                  per_region=True, log=logs.append)
        assert not [m for m in logs if "FAILED" in m], logs
        assert len(sets[figures.ALL_REGIONS]) >= 9 and set(sets) == {"All regions", "A", "B"}
        for files in sets.values():
            for _, png in files:
                assert png.exists() and png.with_suffix(".svg").exists() \
                    and png.with_suffix(".pdf").exists()
        found = figures.existing_figures(out)
        assert len(found[figures.ALL_REGIONS]) == len(sets[figures.ALL_REGIONS])
        html = report.write_summary(tables, out).read_text(encoding="utf-8")
        assert "Injection QC" in html and "G (group of 2)" in html


def test_runspec_roundtrip_and_names():
    with tempfile.TemporaryDirectory() as tmp:
        session = _session(tmp)
        _, out = _run(session, ["A"], ["B", "C"], name="spec")
        spec = pipeline.load_spec(out / "run_parameters.json")
        assert spec.sources == ["A"] and spec.targets == ["B", "C"] and spec.name == "spec"
        path = Path(tmp) / "s.json"
        pipeline.save_spec(spec, path)
        assert RunSpec.from_dict(json.loads(path.read_text())) == spec
    with pytest.raises(ValueError, match="cannot contain"):
        check_run_name("a/b")
    with pytest.raises(ValueError, match="QC threshold"):
        Config(qc_threshold=1.5).validate()
    with pytest.raises(ValueError, match="injection in target"):
        Config(max_target_spill=-0.1).validate()


def test_max_target_spill_parameter():
    session = _session()
    cfg = Config(max_target_spill=0.05, output_dir=session.cfg.output_dir)
    loaded = pipeline.load(session, ["A"], ["C"])
    results = pipeline.analyse(loaded, cfg)
    pairs = results["pair_qc"]
    kept = pairs[(pairs["experiment_id"] == 1002) & (pairs["target"] == "C")]["included"]
    assert bool(kept.iloc[0])                  # 0.03 <= 0.05 now allowed


def test_region_catalogue():
    cat = _session().region_catalogue(Config().excluded_types()).set_index("acronym")
    assert "root" not in cat.index and "brain" not in cat.index   # whole brain
    assert cat.at["B", "n_experiments"] == 4 and cat.at["A", "n_experiments"] == 3
    assert not cat.at["B", "is_partition"] and cat.at["B1", "is_partition"]


def test_experiment_type_options():
    session = _session()
    used = {}
    for td in (False, True):
        for syp in (False, True):
            cfg = Config(include_target_defined=td, include_sypegfp=syp,
                         output_dir=session.cfg.output_dir)
            results = pipeline.run(session, ["A"], ["A", "C"], cfg=cfg)
            ids = set(results["experiment_qc"]["experiment_id"])
            used[(td, syp)] = (1010 in ids, 1011 in ids)
            assert results["metadata"]["spec"]["include_sypegfp"] == syp
    assert used == {(False, False): (False, False), (False, True): (False, True),
                    (True, False): (True, False), (True, True): (True, True)}

    results, _ = _run(session, ["A"], ["A", "C"])
    assert results["metadata"]["excluded_experiments"] == {"target-defined": 1, "SypEGFP": 1}

    cfg = Config(include_target_defined=True, include_sypegfp=True,
                 output_dir=session.cfg.output_dir)
    results = pipeline.run(session, ["A"], ["A", "C"], cfg=cfg)
    qc = results["experiment_qc"].set_index("experiment_id")
    assert qc.at[1010, "experiment_type"] == "target-defined"
    assert not qc.at[1010, "is_cre"] and qc.at[1010, "transgenic_line"] == "Ai75"
    assert qc.at[1011, "experiment_type"] == "SypEGFP" and qc.at[1011, "is_cre"]
    row = results["cohort_sizes"].set_index(["source", "target"]).loc[("A", "A")]
    assert row["n_target_defined"] == 1 and row["n_sypegfp"] == 1
    assert row["n_cre"] + row["n_wild_type"] + row["n_target_defined"] == row["n"]


def test_wild_type_and_cre_labels():
    results, _ = _run(_session(), ["A", "B"])
    qc = results["experiment_qc"].set_index("experiment_id")
    assert qc.at[1001, "is_cre"] and qc.at[1001, "transgenic_line"] == "Cre-X"
    assert not qc.at[1002, "is_cre"] and qc.at[1002, "transgenic_line"] == "wild-type"


def test_settings_without_option_are_from_older_versions():
    old = RunSpec.from_dict({"sources": ["A"]})
    assert old.include_target_defined and old.include_sypegfp
    v21 = RunSpec.from_dict({"sources": ["A"], "include_target_defined": False})
    assert not v21.include_target_defined and v21.include_sypegfp
    new = RunSpec(sources=["A"])
    assert not new.include_target_defined and not new.include_sypegfp



def test_ipsi_contra():
    session = _session()
    cfg = Config(ipsi_contra=True, output_dir=session.cfg.output_dir)
    plain = pipeline.run(session, ["A", "B"], ["A", "B", "D"])
    results = pipeline.run(session, ["A", "B"], ["A", "B", "D"], cfg=cfg)
    for name in ("experiment_qc", "pair_qc", "strength_experiments", "rank_experiments"):
        assert results[name].equals(plain[name])        # main analysis unchanged
    assert "ipsi_contra_cells" not in plain

    sides = results["ipsi_contra_injections"].set_index("experiment_id")
    assert sides.at[1005, "injection_side"] == "left"
    assert sides.at[1004, "injection_side"] == "right"
    assert sides.at[1004, "side_fraction"] == pytest.approx(0.7)
    assert sides.at[1001, "side_fraction"] == 1.0

    values = results["ipsi_contra_experiments"].set_index(["experiment_id", "target"])
    combined = results["strength_experiments"].set_index(["experiment_id", "target"])["value"]
    for key in [(1001, "D"), (1005, "A"), (1004, "D")]:
        row = values.loc[key]
        assert row["ipsi_value"] + row["contra_value"] == pytest.approx(combined[key])
    assert values.loc[(1005, "A"), "contra_value"] == pytest.approx(0.25 * combined[(1005, "A")])
    zero = values.loc[(1002, "D")]                      # nothing ipsilateral
    assert zero["ipsi_state"] == "zero" and np.isnan(zero["contra_ipsi_ratio"])
    assert zero["laterality_index"] == 1.0
    assert values.loc[(1001, "D"), "laterality_index"] == pytest.approx(-0.5)
    assert values.loc[(1001, "D"), "contra_ipsi_ratio"] == pytest.approx(1 / 3)
    self_pair = values.loc[(1001, "A")]
    assert self_pair["ipsi_state"] == "injection site" and np.isnan(self_pair["ipsi_value"])
    assert self_pair["contra_value"] > 0

    cells = results["ipsi_contra_cells"].set_index(["source", "target"])
    assert cells.at[("A", "D"), "n_ipsi_zero"] == 1
    assert cells.at[("A", "D"), "ratio_n"] == cells.at[("A", "D"), "n_paired"] - 1
    assert cells.at[("A", "A"), "ipsi_n"] == 0 and cells.at[("A", "A"), "contra_n"] > 0
    assert results["metadata"]["spec"]["ipsi_contra"]

    with tempfile.TemporaryDirectory() as tmp:
        out = pipeline.save(results, Path(tmp) / "run")
        tables = figures.load_run(out)
        logs = []
        sets = figures.render_all(tables, {}, out / "figures", per_region=True,
                                  log=logs.append)
        assert not [m for m in logs if "FAILED" in m], logs
        names = {p.name for _, p in sets[figures.ALL_REGIONS]}
        assert {"Fig12_ipsi_contra_matrix_log.png", "Fig13_ipsi_contra_log.png"} <= names
        assert "Ipsilateral and contralateral" in report.summary_html(tables)
        assert pipeline.load_spec(out / "run_parameters.json").ipsi_contra

    loaded = pipeline.load(session, ["A"])
    with pytest.raises(ValueError, match="ipsi/contra"):
        pipeline.analyse(loaded, cfg)


def test_injection_side_from_coordinate():
    session = _session()
    loaded = pipeline.load(session, ["A", "B"], cfg=Config(ipsi_contra=True))
    qc_table = pipeline.analyse(loaded, Config(ipsi_contra=True))["experiment_qc"]
    sides = ipsi_contra.injection_sides(loaded["hemisphere_unionizes"], qc_table,
                                        session.ontology.partition_ids(),
                                        {1: "left", 2: "right"},
                                        "normalized_projection_volume", midline_um=6000.0)
    sides = sides.set_index("experiment_id")
    assert (sides["coordinate_side"] == "right").all()      # all at z = 7000
    assert not sides.at[1005, "sides_agree"] and sides.at[1001, "sides_agree"]


def test_run_manifest():
    with tempfile.TemporaryDirectory() as tmp:
        session = _session(tmp)
        results, out = _run(session, ["A", "B"], ["A", "C"], name="manifest")
        manifest = json.loads((out / "run_manifest.json").read_text(encoding="utf-8"))
        assert manifest["software"]["version"] == results["metadata"]["software_version"]
        assert "pandas" in manifest["software"]["packages"]
        assert manifest["settings"]["sources"] == ["A", "B"]
        assert manifest["regions"]["sources"]["B"][0]["acronym"] == "B"
        exps = manifest["experiments"]
        assert exps["excluded_by_type"] == {"target-defined": [1010], "SypEGFP": [1011]}
        assert set(exps["accepted"]["A"]) == {1001, 1002}
        files = {r["file"] for r in manifest["results"]}
        assert {"experiment_qc.csv", "run_parameters.json", "run_log.txt"} <= files
        assert tmp not in json.dumps(manifest)               # no local paths
        assert provenance.verify(out) == []
        with open(out / "strength_cells.csv", "a", encoding="utf-8") as handle:
            handle.write("edited\n")
        assert provenance.verify(out) == ["result file changed: strength_cells.csv"]


def test_figure_style():
    from tracer_connectivity.figures import customize as cz
    from tracer_connectivity.figures.style import P, plt
    assert cz.is_default(None) and cz.is_default({"global": {"cmap": "Blues"}})
    style = cz.clean({"global": {"cmap": "viridis", "unknown": 1},
                      "figures": {"Fig2": {"ymin": 0.5, "title": "", "bad": 3}}})
    assert style["global"]["cmap"] == "viridis" and "unknown" not in style["global"]
    assert style["figures"] == {"Fig2": {"ymin": 0.5}}
    with cz.style_context(style):                      # palette set while drawing...
        assert P.cmap == "viridis"
    assert P.cmap == "Blues"                           # ...and restored afterwards

    fig, ax = plt.subplots()
    ax.scatter([1, 2, 3, 4], [0.1, 0.6, 0.9, 2.0])
    warnings = cz.apply_overrides(fig, {"ymin": 0.5, "ymax": 1.0, "title": "T"})
    assert ax.get_ylim() == (0.5, 1.0)
    assert any("2 data point(s)" in w for w in warnings)  # points hidden are reported
    plt.close(fig)

    with tempfile.TemporaryDirectory() as tmp:
        session = _session(tmp)
        _, out = _run(session, ["A", "B"], name="styled")
        tables = figures.load_run(out)
        logs = []
        figures.render_all(tables, {"style": style}, out / "figures", log=logs.append)
        assert not [m for m in logs if "FAILED" in m], logs
        saved = cz.run_style(out / "figures")            # the style travels with the run
        assert saved["global"]["cmap"] == "viridis" and saved["figures"]["Fig2"]["ymin"] == 0.5
        figures.render_all(tables, {}, out / "figures", log=logs.append)
        assert not (out / "figures" / cz.STYLE_FILE).exists()


def test_customize_panel_starts_from_default_style():
    """The panel's fields hold the default style before any run is opened, and editing one
    field changes only that setting (regression: blank fields replaced the whole style)."""
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from tracer_connectivity.figures import customize as cz
    from tracer_connectivity.gui.customize_panel import CustomizePanel
    panel = CustomizePanel()
    panel.set_figure("Fig1", "Fig1")
    panel.f["title"].setText("QC")
    assert cz.changed_settings(panel.style()) == {"figures": {"Fig1": {"title": "QC"}}}
    panel.restore_defaults()
    assert cz.is_default(panel.style())
    panel.deleteLater()
    app.processEvents()
