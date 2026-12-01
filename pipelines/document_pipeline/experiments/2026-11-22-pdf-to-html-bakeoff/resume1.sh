#!/bin/sh
# Stage-1 resume chain (idempotent: finished cells are skipped). Run from this directory.
R="uv run --no-project --with pymupdf==1.28.0 --with markdown-it-py==4.3.0 python run.py --stage 1"
$R --tool marker1 --phase convert; echo "rc-convert $?"
$R --phase determinism; echo "rc-det $?"
$R --phase fragments; echo "rc-frag $?"
df -h /System/Volumes/Data | tail -1
