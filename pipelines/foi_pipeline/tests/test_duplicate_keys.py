"""A repeated key silently replaces the earlier entry, so neither code nor config may have one."""
import ast
import json
from collections import Counter
from pathlib import Path

PIPELINE = Path(__file__).parents[1]
SRC = PIPELINE.parents[1] / "src" / "lib"


def _repeated(keys):
    return [k for k, n in Counter(keys).items() if n > 1]


def test_no_dict_literal_repeats_a_key():
    found = []
    for path in sorted([*PIPELINE.glob("steps/*/*.py"), *SRC.rglob("*.py")]):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Dict):
                continue
            keys = [ast.dump(k) for k in node.keys if k is not None]
            found += [f"{path.name}:{node.lineno} {k}" for k in _repeated(keys)]
    assert found == []


def test_no_step_config_repeats_a_key():
    found = []

    def pairs(path):
        def hook(items):
            found.extend(f"{path.parent.name}/{path.name}: {k}" for k in _repeated(k for k, _ in items))
            return dict(items)
        return hook

    for path in sorted(PIPELINE.glob("steps/*/*.json")):
        if path.name not in ("output.json", "errors.json"):
            json.loads(path.read_text(), object_pairs_hook=pairs(path))
    assert found == []
