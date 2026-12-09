"""Build the complete source and portable DS3 Battery Monitor releases."""

import importlib.metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from scripts.setup_env import missing_requirements, validate_frontend, workspace_environment


ROOT = Path(__file__).resolve().parent
APP = "DS3BatteryMonitor"
RELEASE_NAME = "DS3-Battery-Monitor"
FRONTEND = ROOT / "frontend"
SKIP_DIRECTORIES = {"node_modules", ".next", "__pycache__", ".git", ".turbo"}
DOCUMENTATION = ("README.md", "DEVELOPMENT.md", "CHANGELOG.md", "THIRD_PARTY_NOTICES.md", "LICENSE")


def tree_files(directory: Path):
    for folder, directories, filenames in os.walk(directory):
        directories[:] = [name for name in directories if name not in SKIP_DIRECTORIES]
        for name in filenames:
            if not name.endswith((".pyc", ".pyo", ".tsbuildinfo")):
                yield Path(folder) / name


def write_zip(path: Path, files, parent: Path, folder: str):
    with NamedTemporaryFile(dir=path.parent, suffix=".zip", delete=False) as pending:
        temporary = Path(pending.name)
    try:
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            for file in sorted(files):
                archive.write(file, (Path(folder) / file.relative_to(parent)).as_posix())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Created {path.relative_to(ROOT)}", flush=True)


def runtime_notices(destination: Path):
    for notice in tree_files(ROOT / "licenses"):
        target = destination / notice.relative_to(ROOT / "licenses")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(notice, target)
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", destination / "CPython.txt")

    for name in ("bottle", "cffi", "clr-loader", "pycparser", "pythonnet", "pywebview",
                 "typing-extensions", "PyInstaller", "packaging", "altgraph", "setuptools"):
        package = importlib.metadata.distribution(name)
        for file in package.files or ():
            if "dist-info" in file.parts[0] and file.name.lower().startswith(("license", "copying", "notice")):
                target = destination / name / file.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(package.locate_file(file), target)


def source_files():
    for filename in (*DOCUMENTATION, "main.py", "build_release.py", "ds3-battery.ico", "setup.bat",
                     "launch.bat", "build.bat", "requirements.txt", "requirements-dev.txt", ".gitignore"):
        yield ROOT / filename
    for directory in ("docs", "ds3_battery", "frontend", "licenses", "scripts", "tests"):
        yield from tree_files(ROOT / directory)


def main():
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("Build this release with 64-bit Windows CPython.")
    missing = missing_requirements(development=True)
    if missing:
        raise SystemExit("Run setup.bat --build first. Missing or mismatched: " + ", ".join(missing))
    validate_frontend()
    build = ROOT / ".build"
    dist = ROOT / "dist"
    build.mkdir(exist_ok=True)
    dist.mkdir(exist_ok=True)

    environment = {**workspace_environment(), "PYINSTALLER_CONFIG_DIR": str(build / "pyinstaller-cache")}
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed", "--noupx",
         "--name", APP, "--icon", str(ROOT / "ds3-battery.ico"),
         "--workpath", str(build / "pyinstaller-work"), "--specpath", str(build),
         "--distpath", str(build / "portable"),
         "--add-data", f"{FRONTEND / 'out'}:frontend/out",
         "--hidden-import", "webview.platforms.edgechromium",
         "--hidden-import", "webview.platforms.winforms",
         str(ROOT / "main.py")],
        env=environment, cwd=ROOT, check=True,
    )
    bundle = build / "portable" / APP
    for file in DOCUMENTATION:
        shutil.copyfile(ROOT / file, bundle / file)
    (bundle / "docs").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "docs" / "demo.png", bundle / "docs" / "demo.png")
    runtime_notices(bundle / "licenses")

    write_zip(dist / (RELEASE_NAME + "-Portable.zip"), tree_files(bundle), bundle, APP)
    write_zip(dist / (RELEASE_NAME + "-Source.zip"), source_files(), ROOT, RELEASE_NAME + "-Source")


if __name__ == "__main__":
    main()
