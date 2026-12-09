"""Create and repair the source launcher environment from the pinned manifests."""

import argparse
import importlib.metadata
import importlib.util
import os
import subprocess
import sys
import venv
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / "Scripts" / "python.exe"
FRONTEND = ROOT / "frontend" / "out"
RUNTIME_MANIFEST = ROOT / "requirements.txt"
BUILD_MANIFEST = ROOT / "requirements-dev.txt"


class SetupError(RuntimeError):
    """An actionable launcher or development setup failure."""


class _PageAssets(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.references: set[str] = set()

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        values = dict(attributes)
        reference = values.get("src") if tag in ("script", "img") else None
        if tag == "link" and values.get("rel") in ("stylesheet", "preload", "modulepreload", "icon"):
            reference = values.get("href")
        if reference:
            self.references.add(reference)


def validate_frontend() -> None:
    index = FRONTEND / "index.html"
    if not index.is_file():
        raise SetupError("frontend/out/index.html is missing. Extract the full source ZIP or rebuild the frontend.")
    parser = _PageAssets()
    parser.feed(index.read_text(encoding="utf-8"))
    has_javascript = False
    for reference in sorted(parser.references):
        url = urlsplit(reference)
        if url.scheme in ("data", "blob"):
            continue
        if url.scheme or url.netloc:
            raise SetupError("The compiled frontend references an external asset. Rebuild the desktop frontend.")
        if not url.path:
            continue
        asset = (FRONTEND / unquote(url.path).lstrip("/")).resolve()
        if not asset.is_relative_to(FRONTEND.resolve()) or not asset.is_file():
            raise SetupError(f"Frontend file {url.path} is missing. Extract the full source ZIP or rebuild the frontend.")
        has_javascript = has_javascript or asset.suffix == ".js"
    if not has_javascript:
        raise SetupError("The compiled frontend JavaScript is missing. Extract the full source ZIP or rebuild the frontend.")


def pinned_packages(*, development: bool = False) -> dict[str, str]:
    files = (RUNTIME_MANIFEST, BUILD_MANIFEST) if development else (RUNTIME_MANIFEST,)
    pins = {}
    for manifest in files:
        for line in manifest.read_text(encoding="utf-8").splitlines():
            constraint = line.partition("#")[0].strip()
            if constraint and not constraint.startswith("-r "):
                name, version = constraint.split("==", 1)
                pins[name.strip()] = version.strip()
    return pins


def missing_requirements(*, development: bool = False) -> list[str]:
    missing = []
    for name, version in pinned_packages(development=development).items():
        try:
            installed = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            installed = None
        if installed != version:
            missing.append(f"{name}=={version}")
    return missing


def workspace_environment() -> dict[str, str]:
    temporary = ROOT / ".build" / "tmp"
    temporary.mkdir(parents=True, exist_ok=True)
    return {
        **os.environ, "TEMP": str(temporary), "TMP": str(temporary),
        "PIP_CACHE_DIR": str(temporary.parent / "pip-cache"),
    }


def _install_packages(development: bool) -> None:
    missing = missing_requirements(development=development)
    if not missing:
        return
    print("Installing or repairing the project's local Python dependencies.", flush=True)
    environment = workspace_environment()
    try:
        if importlib.util.find_spec("pip") is None:
            subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"], env=environment, check=True)
        manifest = BUILD_MANIFEST if development else RUNTIME_MANIFEST
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
             "--require-virtualenv", "-r", str(manifest)], env=environment, check=True,
        )
    except subprocess.CalledProcessError as error:
        raise SetupError("Dependency installation failed. Check your connection to PyPI, then rerun setup.bat.") from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true", help="Suppress setup confirmation when successful")
    parser.add_argument("--build", action="store_true", help="Also prepare pinned PyInstaller dependencies")
    options = parser.parse_args(argv)
    try:
        if sys.platform != "win32" or sys.implementation.name != "cpython" or not (3, 11) <= sys.version_info[:2] < (3, 16):
            raise SetupError("Use CPython 3.11 through 3.15 on Windows.")
        validate_frontend()
        if Path(sys.prefix).resolve() != VENV.resolve():
            if not VENV_PYTHON.is_file():
                print("Creating the local .venv environment.", flush=True)
                venv.EnvBuilder(with_pip=False).create(VENV)
            return subprocess.run(
                [str(VENV_PYTHON), str(Path(__file__).resolve()), *(sys.argv[1:] if argv is None else argv)],
            ).returncode
        _install_packages(options.build)
        if not options.quiet:
            print("Local environment ready. Open launch.bat to start DS3 Battery Monitor.")
        return 0
    except (OSError, SetupError) as error:
        print(f"Setup could not finish. {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
