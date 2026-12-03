"""Convert one PDF with Marker and write normalised blocks. Runs inside the marker venv.

    python -I worker.py --pdf <path> --out <dir> --config <config.json> --store <root>

Writes blocks.json and images/ into --out (an empty directory). Exit codes: 0 ok,
3 version mismatch, 4 unpositioned (nothing written), 1 any other failure (one-line
reason on stderr). See converters/common.py (WORKER_*).
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
# -I drops the script directory from sys.path; add ours and the shared converters dir.
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import common  # noqa: E402
from normalise import normalise  # noqa: E402

NAME = "marker"
# Config keys that are not Marker options (handled here, not passed to ConfigParser).
_NON_MARKER_KEYS = {"torch_device"}


def _fail(code: int, reason: str) -> int:
    print(" ".join(reason.split()), file=sys.stderr)
    return code


def _page_sizes(pdf: Path) -> list[tuple[float, float]]:
    import pypdfium2  # pyright: ignore[reportMissingImports]

    doc = pypdfium2.PdfDocument(str(pdf))
    try:
        return [tuple(doc[i].get_size()) for i in range(len(doc))]
    finally:
        doc.close()


def _convert(pdf: Path, cfg: dict) -> tuple[dict, dict]:
    # Imported here, after the model-cache and device variables are in os.environ.
    from marker.config.parser import ConfigParser  # pyright: ignore[reportMissingImports]
    from marker.models import create_model_dict  # pyright: ignore[reportMissingImports]

    options = {k: v for k, v in cfg.items() if k not in _NON_MARKER_KEYS and v is not None}
    options["output_format"] = "json"
    parser = ConfigParser(options)
    converter = parser.get_converter_cls()(
        config=parser.generate_config_dict(),
        artifact_dict=create_model_dict(),
        processor_list=parser.get_processors(),
        renderer=parser.get_renderer(),
        llm_service=parser.get_llm_service(),
    )
    rendered = converter(str(pdf))
    return serialise_document(rendered)


def serialise_document(rendered: Any) -> tuple[dict, dict]:
    """Return (document dict, metadata) for normalise().

    Marker's ``images`` dicts are keyed by ``BlockId``, which pydantic cannot turn
    into a hashable Python dict key: ``model_dump()`` raises ``TypeError:
    unhashable type: 'dict'``. Its ``model_dump_json()`` handles those keys (and is
    what Marker's own JSON output path uses), so round-trip through JSON. Image
    keys then arrive as the block-id strings that normalise() expects.
    """
    return json.loads(rendered.model_dump_json(exclude=["metadata"])), rendered.metadata


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Convert one PDF with Marker.")
    ap.add_argument("--pdf", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--config", required=True, type=Path)
    ap.add_argument("--store", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        pinned = common.pinned_version(NAME)
        installed = importlib.metadata.version(common.CONVERTER_PACKAGES[NAME])
        if installed != pinned:
            return _fail(
                common.WORKER_VERSION_MISMATCH,
                f"version mismatch: installed {NAME} {installed}, pinned {pinned}",
            )
        cfg = json.loads(args.config.read_text(encoding="utf-8"))
        config_hash = common.config_sha256(args.config)

        # Before any marker/surya/torch import: they read these at import time.
        common.set_model_cache_env(args.store)
        if cfg.get("torch_device"):
            os.environ["TORCH_DEVICE"] = str(cfg["torch_device"])  # marker.settings.TORCH_DEVICE

        document, metadata = _convert(args.pdf, cfg)
        normalised, images = normalise(document, metadata, _page_sizes(args.pdf))
        common.write_blocks(args.out, NAME, installed, config_hash, normalised, images)
    except common.Unpositioned as exc:
        return _fail(common.WORKER_UNPOSITIONED, f"ConversionUnpositioned: {exc}")
    except Exception as exc:  # noqa: BLE001 - one-line reason for the caller
        return _fail(common.WORKER_FAILED, f"{type(exc).__name__}: {exc}")
    return common.WORKER_OK


if __name__ == "__main__":
    sys.exit(main())
