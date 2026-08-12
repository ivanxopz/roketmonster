from pathlib import Path

project_root = Path(SPECPATH)
hidden_imports = ["keyring.backends.Windows", "logging.config"]

analysis = Analysis(
    [str(project_root / "src" / "roketmonster" / "presentation" / "desktop" / "app.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=[
        (str(project_root / "alembic.ini"), "."),
        (str(project_root / "migrations"), "migrations"),
        (str(project_root / "assets"), "assets"),
    ],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "mypy", "ruff"],
    noarchive=False,
    optimize=1,
)

python_archive = PYZ(analysis.pure)

executable = EXE(
    python_archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="ROKETMONSTER-0.3.2",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(project_root / "assets" / "branding" / "roketmonster.ico"),
    version=str(project_root / "packaging" / "windows_version_info.txt"),
)

bundle = COLLECT(
    executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="ROKETMONSTER",
)
