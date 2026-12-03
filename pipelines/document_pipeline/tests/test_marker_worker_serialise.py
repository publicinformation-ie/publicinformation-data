"""The Marker worker's JSON serialisation step, without importing Marker or torch.

Marker keys image dictionaries by ``BlockId``. pydantic's ``model_dump()`` cannot
serialise those keys (``TypeError: unhashable type: 'dict'``); its
``model_dump_json()`` can, and is what Marker's own output path uses. The worker
must therefore go through JSON, not ``model_dump()``.
"""

import importlib.util
import sys
from pathlib import Path

CONVERTERS = Path(__file__).resolve().parents[1] / "converters"
sys.path.insert(0, str(CONVERTERS))


def _load_worker():
    spec = importlib.util.spec_from_file_location(
        "marker_worker", CONVERTERS / "marker" / "worker.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


worker = _load_worker()


class _Rendered:
    metadata = {"page_stats": [{"page_id": 0, "text_extraction_method": "pdftext"}]}

    def model_dump_json(self, *, exclude):
        assert exclude == ["metadata"]
        return '{"children": [], "block_type": "Document"}'

    def model_dump(self, **kwargs):
        raise AssertionError("model_dump cannot serialise BlockId-keyed images")


def test_worker_serialises_rendered_document_via_json():
    document, metadata = worker.serialise_document(_Rendered())
    assert document == {"children": [], "block_type": "Document"}
    assert metadata == _Rendered.metadata
