"""Shared helpers for the isolated converter runtimes (stdlib only, main env).

Imported by each converter's setup_env.py and by the convert_pdfs step. It must
never import marker or docling.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

CONVERTERS_DIR = Path(__file__).resolve().parent
REPO_ROOT = CONVERTERS_DIR.parents[2]
STORE_ENV_VAR = "DOCUMENT_PIPELINE_STORE"

# Interpreter the lock files were resolved for (uv pip compile --python-version).
PYTHON_VERSION = "3.12"

# converter name -> distribution whose installed version must equal the pin.
CONVERTER_PACKAGES = {"marker": "marker-pdf", "docling": "docling"}

EXIT_READY = 0
EXIT_MISSING = 1
EXIT_VERSION_MISMATCH = 2

# worker.py exit codes (the contract convert_pdfs is built against).
WORKER_OK = 0
WORKER_FAILED = 1
WORKER_VERSION_MISMATCH = 3
WORKER_UNPOSITIONED = 4

# Block types that are page furniture (excluded from body and coverage, design D7).
MARKER_FURNITURE_TYPES = frozenset({"PageHeader", "PageFooter"})
DOCLING_FURNITURE_LABELS = frozenset({"page_header", "page_footer"})


class Unpositioned(ValueError):
    """A converter block lacks a page number or bounding box (ConversionUnpositioned)."""


def model_cache_env(store: Path | str) -> dict[str, str]:
    """Model-cache environment variables, all under <store>/models.

    Sources (read from the pinned wheels, not guessed):
    - HF_HOME, TORCH_HOME: the Hugging Face and torch conventions.
    - MODEL_CACHE_DIR: surya-ocr 0.17.1 `surya/settings.py` `Settings.MODEL_CACHE_DIR`
      (default `user_cache_dir("datalab")/models`), a pydantic BaseSettings field read
      from the environment with no prefix. marker-pdf 1.10.2 reuses surya's settings.
    - DOCLING_ARTIFACTS_PATH: docling-slim 2.151.1 `docling/datamodel/settings.py`
      `artifacts_path` under `env_prefix="DOCLING_"`.
    """
    models = Path(store) / "models"
    return {
        "HF_HOME": str(models / "huggingface"),
        "TORCH_HOME": str(models / "torch"),
        "MODEL_CACHE_DIR": str(models / "datalab"),
        "DOCLING_ARTIFACTS_PATH": str(models / "docling"),
    }


def set_model_cache_env(store: Path | str) -> None:
    """Export the model-cache variables. Call before importing marker, docling or torch."""
    for key, value in model_cache_env(store).items():
        Path(value).mkdir(parents=True, exist_ok=True)
        os.environ[key] = value


def safe_image_name(block_id: str) -> str:
    """Filesystem-safe stem for a block id such as '/page/5/Figure/1' or '#/pictures/3'."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", block_id).strip("_")


def image_ext(data: bytes) -> str:
    """File extension from magic bytes (native format, never re-encoded)."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:4] in (b"GIF8",):
        return "gif"
    raise ValueError("unrecognised image format")


def round_bbox(bbox: list[float]) -> list[float]:
    return [round(float(v), 2) for v in bbox]


def write_blocks(
    out_dir: Path | str,
    converter: str,
    converter_version: str,
    config_hash: str,
    normalised: dict,
    images: dict[str, bytes],
) -> None:
    """Write images/ then blocks.json (last, atomically) into an existing empty dir."""
    out = Path(out_dir)
    if images:
        (out / "images").mkdir(parents=True, exist_ok=True)
    for rel in sorted(images):
        (out / rel).write_bytes(images[rel])
    doc = {
        "converter": converter,
        "converter_version": converter_version,
        "config_sha256": config_hash,
        "page_count": normalised["page_count"],
        "pages": normalised["pages"],
        "blocks": normalised["blocks"],
    }
    tmp = out / "blocks.json.tmp"
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(out / "blocks.json")


def store_root() -> Path:
    """Store root: $DOCUMENT_PIPELINE_STORE, else <repo>/.cache/document_pipeline."""
    override = os.environ.get(STORE_ENV_VAR)
    if override:
        return Path(override).expanduser().resolve()
    return REPO_ROOT / ".cache" / "document_pipeline"


def venv_path(name: str) -> Path:
    return store_root() / "envs" / name


def venv_python(name: str) -> Path:
    return venv_path(name) / "bin" / "python"


def config_sha256(path: Path | str) -> str:
    """sha256 of the canonical JSON (sorted keys, no whitespace) of a config file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def pinned_version(name: str) -> str:
    """The `==` pin of the converter's main package in its requirements.in."""
    package = CONVERTER_PACKAGES[name]
    text = (CONVERTERS_DIR / name / "requirements.in").read_text(encoding="utf-8")
    match = re.search(rf"^{re.escape(package)}==(\S+)\s*$", text, re.MULTILINE)
    if not match:
        raise ValueError(f"no {package}== pin in {name}/requirements.in")
    return match.group(1)


def installed_version(name: str) -> str | None:
    """Version of the converter package inside its venv, or None if absent.

    Runs the venv's interpreter isolated (-I); makes no network call and does
    not import the converter package.
    """
    python = venv_python(name)
    if not python.exists():
        return None
    code = (
        "import importlib.metadata as m, sys\n"
        "try:\n"
        f"    print(m.version({CONVERTER_PACKAGES[name]!r}))\n"
        "except m.PackageNotFoundError:\n"
        "    sys.exit(3)\n"
    )
    try:
        proc = subprocess.run(
            [str(python), "-I", "-c", code], capture_output=True, text=True, timeout=60
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def check(name: str) -> tuple[str, int]:
    """Return (status line, exit code) for a converter's venv."""
    installed = installed_version(name)
    if installed is None:
        return "missing", EXIT_MISSING
    if installed != pinned_version(name):
        return f"version-mismatch ({installed})", EXIT_VERSION_MISMATCH
    return "ready", EXIT_READY


def setup(name: str) -> int:
    """Create the venv and install the hash-locked requirements. No model download."""
    path = venv_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["uv", "venv", "--python", PYTHON_VERSION, str(path)], check=True)
    subprocess.run(
        [
            "uv", "pip", "install", "--require-hashes",
            "-r", str(CONVERTERS_DIR / name / "requirements.lock"),
            "--python", str(venv_python(name)),
        ],
        check=True,
    )  # fmt: skip
    return EXIT_READY


def main(default_name: str | None, argv: list[str] | None = None) -> int:
    """CLI shared by every converter's setup_env.py.

    Exit codes with --check: 0 ready, 1 missing, 2 version-mismatch.
    """
    parser = argparse.ArgumentParser(description="Create or verify a converter venv.")
    parser.add_argument("name", nargs="?", default=default_name, choices=sorted(CONVERTER_PACKAGES))
    parser.add_argument("--check", action="store_true", help="report status only; no changes")
    args = parser.parse_args(argv)
    if not args.name:
        parser.error("converter name required")
    if args.check:
        status, code = check(args.name)
        print(status)
        return code
    return setup(args.name)


if __name__ == "__main__":
    sys.exit(main(None))
