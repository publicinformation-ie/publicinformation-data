"""Create or verify the docling venv under $DOCUMENT_PIPELINE_STORE/envs/docling.

Usage: setup_env.py [docling] [--check]. See converters/common.py.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main("docling"))
