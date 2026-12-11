# PyInstaller recipe for the standalone desktop program.
# Build from the repository folder:  pyinstaller packaging/tracer_connectivity.spec
# Result: dist/TracerConnectivity/ (TracerConnectivity.exe and its libraries).

import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = os.path.dirname(SPECPATH)      # repository folder

# AllenSDK is imported only when needed, which PyInstaller follows; it also needs the
# schema files of its NWB dependencies (pynwb, hdmf) at import time.
hidden = collect_submodules("tracer_connectivity") + [
    # matplotlib loads the writer of each file format only when saving
    "matplotlib.backends.backend_agg", "matplotlib.backends.backend_svg",
    "matplotlib.backends.backend_pdf"]
datas = []
# the window's icons and logo, then the NWB schema files AllenSDK needs
datas += collect_data_files("tracer_connectivity",
                            includes=["gui/assets/*.svg", "gui/assets/fonts/*.ttf",
                                      "gui/assets/fonts/*.txt"])
for package in ("allensdk", "pynwb", "hdmf"):
    datas += collect_data_files(package, include_py_files=False)
# package versions for run_manifest.json
for package in ("numpy", "pandas", "matplotlib", "networkx", "scipy", "scikit-image",
                "allensdk", "PySide6"):
    datas += copy_metadata(package)

# AllenSDK dependencies that this program never imports
EXCLUDES = ["tkinter", "IPython", "jupyter", "notebook", "pytest", "boto3", "botocore",
            "s3transfer", "psycopg2", "tables", "sqlalchemy", "statsmodels", "seaborn",
            "sklearn", "aiohttp", "numba", "llvmlite"]

analysis = Analysis(
    [os.path.join(ROOT, "run_gui.py")],
    pathex=[ROOT],
    hiddenimports=hidden,
    datas=datas,
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="TracerConnectivity",
    console=False,
    icon=os.path.join(SPECPATH, "logo.ico"),
)
COLLECT(exe, analysis.binaries, analysis.datas, name="TracerConnectivity")
