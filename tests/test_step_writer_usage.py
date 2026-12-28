"""Every step tells its writer which file it reads, so an interrupted run is
not resumed once that file has changed."""
import ast
from pathlib import Path

PIPELINES = Path(__file__).resolve().parent.parent / "pipelines"


def _writer_calls(path, function=None):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    if function is not None:
        tree = next(n for n in ast.walk(tree)
                    if isinstance(n, ast.FunctionDef) and n.name == function)
    return [n for n in ast.walk(tree)
            if isinstance(n, ast.Call)
            and getattr(n.func, "id", None) == "IncrementalWriter"]


def _input_path(call):
    return next((k.value for k in call.keywords if k.arg == "input_path"), None)


def test_every_writer_passes_input_path():
    steps = sorted(PIPELINES.glob("*/steps/*/process.py"))
    calls = [(path, call) for path in steps for call in _writer_calls(path)]
    assert len(calls) > 50
    missing = [f"{path.relative_to(PIPELINES)}:{call.lineno}"
               for path, call in calls if _input_path(call) is None]
    assert missing == []


def test_the_retry_writer_reads_no_input_file():
    (call,) = _writer_calls(
        PIPELINES / "foi_pipeline/steps/find_foi_pages/process.py", "retry")
    value = _input_path(call)
    assert isinstance(value, ast.Constant) and value.value is None
