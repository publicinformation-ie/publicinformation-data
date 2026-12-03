"""Create or verify the marker venv under $DOCUMENT_PIPELINE_STORE/envs/marker.

Usage: setup_env.py [marker] [--check]. See converters/common.py.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main("marker"))
