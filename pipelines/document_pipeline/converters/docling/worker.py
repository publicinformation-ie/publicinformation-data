"""Convert one PDF with Docling and write normalised blocks. Runs inside the docling venv.

    python -I worker.py --pdf <path> --out <dir> --config <config.json> --store <root>

Writes blocks.json and images/ into --out (an empty directory). Exit codes: 0 ok,
3 version mismatch, 4 unpositioned (nothing written), 1 any other failure (one-line
reason on stderr). See converters/common.py (WORKER_*).
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# -I drops the script directory from sys.path; add ours and the shared converters dir.
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import common  # noqa: E402
from normalise import normalise  # noqa: E402

NAME = "docling"


def _fail(code: int, reason: str) -> int:
    print(" ".join(reason.split()), file=sys.stderr)
    return code


def _convert(pdf: Path, cfg: dict, raw_dir: Path) -> tuple[dict, list[int]]:
    """Convert, save the DoclingDocument JSON (+ referenced images) into raw_dir.

    Returns (the JSON as a dict, 1-based pages that contain OCR'd cells).
    """
    # Imported here, after the model-cache variables are in os.environ.
    from docling.datamodel.base_models import InputFormat  # pyright: ignore[reportMissingImports]
    from docling.datamodel.pipeline_options import PdfPipelineOptions  # pyright: ignore[reportMissingImports]
    from docling.document_converter import DocumentConverter, PdfFormatOption  # pyright: ignore[reportMissingImports]
    from docling_core.types.doc import ImageRefMode  # pyright: ignore[reportMissingImports]

    opts = PdfPipelineOptions()
    opts.generate_picture_images = bool(cfg["generate_picture_images"])
    opts.images_scale = float(cfg["images_scale"])
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )
    result = converter.convert(str(pdf))
    json_path = raw_dir / "docling.json"
    result.document.save_as_json(
        json_path,
        image_mode=ImageRefMode[cfg["image_ref_mode"]],
        artifacts_dir=Path("artifacts"),
    )
    # TextCell.from_ocr lives on the in-memory page cells, not in the saved JSON.
    ocr_pages = sorted(
        page.page_no for page in result.pages if any(cell.from_ocr for cell in page.cells)
    )
    return json.loads(json_path.read_text(encoding="utf-8")), ocr_pages


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Convert one PDF with Docling.")
    ap.add_argument("--pdf", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--config", required=True, type=Path)
    ap.add_argument("--store", required=True, type=Path)
    args = ap.parse_args(argv)

    raw_dir: Path | None = None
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

        # Before any docling/torch import: they read these at import time.
        common.set_model_cache_env(args.store)

        raw_dir = Path(tempfile.mkdtemp(prefix="docling-raw-", dir=args.out))
        document, ocr_pages = _convert(args.pdf, cfg, raw_dir)
        normalised, images = normalise(
            document, lambda uri: (raw_dir / uri).read_bytes(), ocr_pages
        )
        common.write_blocks(args.out, NAME, installed, config_hash, normalised, images)
    except common.Unpositioned as exc:
        return _fail(common.WORKER_UNPOSITIONED, f"ConversionUnpositioned: {exc}")
    except Exception as exc:  # noqa: BLE001 - one-line reason for the caller
        return _fail(common.WORKER_FAILED, f"{type(exc).__name__}: {exc}")
    finally:
        if raw_dir is not None:
            shutil.rmtree(raw_dir, ignore_errors=True)
    return common.WORKER_OK


if __name__ == "__main__":
    sys.exit(main())
