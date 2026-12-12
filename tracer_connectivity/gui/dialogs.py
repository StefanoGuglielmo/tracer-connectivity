"""Region-specific QC threshold dialog and methods page."""

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel,
                               QTextBrowser, QVBoxLayout)

from .. import APP_NAME, __version__


class ThresholdDialog(QDialog):

    def __init__(self, parent, row):
        super().__init__(parent)
        region = row["region"]
        self.setWindowTitle(f"QC threshold for {region}")
        layout = QVBoxLayout(self)
        levels = ", ".join(f"≥{lvl}: {row[f'n_at_{lvl}']}"
                           for lvl in ("0.9", "0.8", "0.7", "0.6", "0.5"))
        text = QLabel(
            f"<b>No experiment injected in {region} reaches the QC threshold "
            f"{row['threshold']:g}.</b><br><br>"
            f"{row['n_experiments']} experiments have their primary injection in {region}.<br>"
            f"Fraction of the injection inside {region}:<br>"
            f"&nbsp;&nbsp;median <b>{row['median_fraction']:.2f}</b>, "
            f"maximum <b>{row['max_fraction']:.3f}</b><br>"
            f"&nbsp;&nbsp;experiments reaching {levels}<br><br>"
            f"Choose a threshold for {region} only (the other regions keep "
            f"{row['threshold']:g}). {region} must still hold the largest part of each "
            "injection, and experiments with injection in a target are still excluded "
            "from that connection.<br>Lower values accept less clean injections; the "
            "threshold is saved with the results and drawn in Fig1.")
        text.setWordWrap(True)
        text.setMinimumWidth(460)
        layout.addWidget(text)
        form = QFormLayout()
        self.value = QDoubleSpinBox()
        self.value.setRange(0.05, 1.0)
        self.value.setSingleStep(0.05)
        self.value.setDecimals(2)
        self.value.setValue(max(0.05, int(row["median_fraction"] * 20) / 20))
        form.addRow(f"Threshold for {region}", self.value)
        layout.addLayout(form)
        buttons = QDialogButtonBox()
        buttons.addButton("Use this threshold", QDialogButtonBox.AcceptRole)
        buttons.addButton(f"Keep {row['threshold']:g} (no data for {region})",
                          QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


METHODS_HTML = f"""
<h2>{APP_NAME} {__version__}</h2>
<p>Injection QC, projection strength and rank between user-selected brain regions,
from anterograde tracer experiments (Allen Mouse Brain Connectivity Atlas).</p>
<h3>Workflow</h3>
<ol>
<li><b>Regions</b>: pick source (injected) and target regions in the tree; the number
next to each region is how many experiments have their primary injection there.
Combine regions with <i>Group…</i> (values are summed).</li>
<li><b>Analysis</b>: set the injection QC threshold and press <i>Run analysis</i>.</li>
<li><b>Results</b>: Summary, Figures, Tables and Log tabs. Everything is saved in the
run folder; <i>Open run</i> (bottom of the left bar) reopens it later.</li>
<li><b>Figures</b>: <i>Customize</i> changes colours, fonts, axes, legends and sizes,
with a preview; <i>Apply to all figures</i> saves them. Values and scales are not
changed; the panel warns when axis limits hide data points.</li>
<li><b>Appearance</b>: <i>Settings > Appearance</i> chooses the light or dark theme, or
follows Windows (Ctrl+Shift+L switches).</li>
</ol>
<h3>First run with new regions</h3>
<p>The experiments of regions used for the first time are downloaded from the Allen
Institute (about 4 s per experiment, so several minutes for a large region; internet
needed). The line under the region lists shows how many still have to be downloaded,
and the program asks before starting. Downloaded data are kept in the local cache
(<i>allen_cache</i>), so later runs with the same regions start in seconds. The first
run with coronal figures also downloads the atlas annotation once.</p>
<h3>Methods</h3>
<ul>
<li>Experiments: wild type and Cre driver lines whose primary injection lies in a source
region. Two experiment types are excluded unless their box is ticked: target-defined
experiments (Ai75 reporter mice with retrograde CAV2-Cre injected in a target), which label
only the source neurons projecting to that target and are drawn as triangles; and SypEGFP
experiments, which label synaptic terminals instead of whole axons.</li>
<li>Injection QC: the whole-brain dominant injection region must be a source region and hold
at least the QC threshold of the injection. For each connection, experiments with injection in
the target are excluded.</li>
<li>Strength: atlas projection value (normalized projection volume); median and IQR per
connection, no further normalisation.</li>
<li>Rank: position of the target among all analysis-level regions, with the selected
regions as single units and the source removed; comparable only within one region set.</li>
<li>Ipsi/contra (optional): the same experiments and connections, measured in the injected
hemisphere (the one holding most of the injection) and in the other one. Per experiment:
contra/ipsi ratio (undefined when ipsi is 0) and laterality index (contra - ipsi)/(contra +
ipsi), from -1 (ipsilateral only) to +1 (contralateral only). For a region projecting to
itself only the contralateral value is used, since the ipsilateral one is the injection
site.</li>
<li>Absent, NaN and zero values are kept distinct and counted; nothing is converted to zero.
Connections with few experiments are flagged (orange) as exploratory.</li>
<li>Anterograde labelling is not functional connectivity, and A→B and B→A are measured
with different experiments: they are not assumed symmetric.</li>
</ul>
"""


class AboutDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        layout = QVBoxLayout(self)
        view = QTextBrowser()
        view.setHtml(METHODS_HTML)
        layout.addWidget(view)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(620, 560)
