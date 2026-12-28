"""Seeded crash test: kill a step after any durable operation, or part way
through a journal write, resume it, and compare with an uninterrupted run."""
import os
import random

import pytest

import lib.file_utils as fu
from lib import step_journal
from lib.file_utils import IncrementalWriter, append_error, read_json, write_json

SEEDS = 600
BODIES = [1, 2, 3, 4]


class Crash(BaseException):
    pass


class Killer:
    """Counts durable operations and "kills the process" at one of them.
    Nothing reaches the disk after that."""

    def __init__(self):
        self.arm(None)

    def arm(self, at, part=None):
        self.at, self.part = at, part  # part: fraction of a torn journal write
        self.count, self.dead = 0, False

    def operation(self, run, torn=None):
        if self.dead:
            raise Crash
        self.count += 1
        if self.count != self.at:
            return run()
        self.dead = True
        if self.part is None:
            run()
        elif torn is not None:
            torn(self.part)
        raise Crash


class _File:
    def __init__(self, file, killer):
        self.file, self.killer = file, killer

    def write(self, data):
        return self.killer.operation(
            lambda: self.file.write(data),
            lambda part: self.file.write(data[:int(len(data) * part)]))

    def __getattr__(self, name):
        return getattr(self.file, name)


@pytest.fixture
def killer(monkeypatch):
    killer = Killer()
    for name in ("replace", "unlink", "ftruncate"):
        real = getattr(os, name)
        monkeypatch.setattr(os, name, lambda *a, _real=real, **k: killer.operation(
            lambda: _real(*a, **k)))
    real_init = step_journal.Journal.__init__

    def init(journal, path):
        real_init(journal, path)
        journal._file = _File(journal._file, killer)

    monkeypatch.setattr(step_journal.Journal, "__init__", init)
    # A killed process runs no exit hooks.
    monkeypatch.setattr(fu.atexit, "register", lambda *a, **k: None)
    monkeypatch.setattr(fu.atexit, "unregister", lambda *a, **k: None)
    return killer


def _case(rng):
    """One run: what is on disk beforehand, what each input item produces, and
    how the step is invoked."""
    items = []
    for body in BODIES:
        for n in range(rng.randint(1, 3)):
            name = f"{body}-{n}"
            # Keyless records travel with a keyed one: resume knows an item is
            # done by its key.
            records = []
            if rng.random() > 0.2:
                records = [{"id": name, "public_body_id": body, "n": 0}]
                for extra in range(1, rng.randint(1, 4)):
                    record = {"public_body_id": body, "n": extra}
                    if rng.random() < 0.5:
                        record["id"] = name
                    records.append(record)
            items.append({
                "id": name, "public_body_id": body, "records": records,
                "replaces": f"old-{body}" if records and n == 0 and rng.random() < 0.6 else None,
                "dirty": rng.choice([None, None, body, body + 10]),
                "errors": rng.choice([0, 0, 1, 2]),
            })
    previous = [{"id": f"old-{b}", "public_body_id": b, "v": "old"} for b in BODIES]
    previous += [{"id": i["id"], "public_body_id": i["public_body_id"], "v": "old"}
                 for i in items if rng.random() < 0.3]
    target = rng.choice([None, None, rng.choice(BODIES)])
    return {
        "items": items,
        "previous": previous,
        "upstream": sorted(rng.sample(BODIES, rng.randint(0, 3))),
        "target": target,
        "force": rng.random() < 0.3,
    }


def _setup(folder, case):
    (folder / "up").mkdir(parents=True)
    write_json(folder / "output.json", {"metadata": {}, "results": case["previous"]})
    write_json(folder / "up" / "dirty_ids.json", case["upstream"])
    write_json(folder / "input.json", case["items"])
    write_json(folder / "errors.json", [_error("earlier")])


def _error(message):
    return {"step": "s", "timestamp": "t", "error_type": "Boom",
            "error_message": message, "context": {}}


def _step(folder, case, force):
    writer = IncrementalWriter(
        folder / "output.json", "s", key_field="id", force=force,
        upstream_dirty_path=folder / "up" / "dirty_ids.json",
        target_public_body=case["target"], input_path=folder / "input.json",
        record_completed_at=False)
    for item in case["items"]:
        if case["target"] not in (None, item["public_body_id"]):
            continue
        if writer.is_processed(item["id"]):
            continue
        for n in range(item["errors"]):
            append_error(folder, _error(f"{item['id']}/{n}"))
        records = list(item["records"])
        old = item["replaces"]
        if old is not None and writer.is_processed(old):
            writer.results = [r for r in writer.results if r.get("id") != old]
            writer.processed_keys.discard(old)
            records.append({"id": old, "public_body_id": item["public_body_id"], "v": "new"})
        elif old is not None:
            records.append({"id": old, "public_body_id": item["public_body_id"], "v": "new"})
        if item["dirty"] is not None:
            writer.dirty_body_ids.add(item["dirty"])
        writer.append(records)
    writer.finalize()


def _state(folder):
    def load(path):
        return read_json(path) if path.exists() else None

    return {
        "output": load(folder / "output.json"),
        "own_dirty": load(folder / "dirty_ids.json"),
        "upstream_dirty": load(folder / "up" / "dirty_ids.json"),
        "errors": [e["error_message"] for e in load(folder / "errors.json")],
        "left": sorted(p.name for p in folder.glob("output.partial*")),
    }


def test_random_crashes_and_resumes_match_an_uninterrupted_run(tmp_path, killer, capsys):
    crashes = 0
    for seed in range(SEEDS):
        rng = random.Random(seed)
        case = _case(rng)
        whole, broken = tmp_path / f"{seed}-whole", tmp_path / f"{seed}-broken"
        killer.arm(None)
        _setup(whole, case)
        _setup(broken, case)
        killer.arm(None)  # setting up does not count
        _step(whole, case, case["force"])
        operations = killer.count
        before = read_json(broken / "output.json")

        finished = False
        for _ in range(rng.randint(1, 3)):
            partial = (broken / "output.partial.ndjson").exists()
            part = rng.random() if rng.random() < 0.4 else None
            killer.arm(rng.randint(1, operations), part)
            try:
                # Resume without --force; before there is anything to resume,
                # the original command again.
                _step(broken, case, case["force"] and not partial)
                finished = True
            except Crash:
                crashes += 1
                # Killed after finalize() removed the partial file: it is done.
                finished = (not (broken / "output.partial.ndjson").exists()
                            and read_json(broken / "output.json") != before)
            if finished:
                break
        if not finished:
            partial = (broken / "output.partial.ndjson").exists()
            killer.arm(None)
            _step(broken, case, case["force"] and not partial)

        assert _state(broken) == _state(whole), f"seed {seed}"
        capsys.readouterr()
    assert crashes > SEEDS  # the crashes really happened
