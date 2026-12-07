import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

from steps.extract_motions import process

_EXPERIMENTS = Path(__file__).parent.parent / "experiments"
_E = _EXPERIMENTS / "2026-12-07-haiku-vs-deepseek"
_SWEEP = _EXPERIMENTS / "2026-10-07-motion-model-sweep"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sample = _load(_E / "sample_draw.py", "haiku_sample_draw")
PROMPTS = _load(_E / "prompts.py", "haiku_prompts").PROMPTS
SEED = 20261207


def _file(url, body, district=None, chars=1000, extractor="pdfplumber"):
    return {"file_url": url, "public_body_id": body, "municipal_district": district,
            "meeting_date": None, "link_text": url, "extractor": extractor,
            "text": "x" * chars, "motions": [{"motion_text": "old"}]}


def _pools(ocr_per_pool=3):
    districts = ["Ashbourne", "Kells", "Laytown-Bettystown", "Navan", "Ratoath",
                 "Trim", None]

    def extractor(i):
        return "tesseract" if i % 7 == 0 and i // 7 < ocr_per_pool else "pdfplumber"

    return {
        "new_meath": [_file(f"n{i}", 1511, districts[i % 7], 1000 + 100 * i, extractor(i))
                      for i in range(30)],
        "existing_meath": [_file(f"e{i}", 1511, districts[i % 7], 1000 + 100 * i,
                                 extractor(i)) for i in range(40)],
        "other": [_file(f"o{i}", 100 + i % 8, None,
                        90_000 if i % 11 == 0 else 1000 + 100 * i, extractor(i))
                  for i in range(40)],
    }


def test_draw_gives_ten_per_group_and_is_seed_stable():
    a = sample.draw(_pools(), SEED)
    assert Counter(f["group"] for f in a) == {
        "new_meath": 10, "existing_meath": 10, "other": 10}
    assert len({f["file_url"] for f in a}) == 30
    reordered = {k: list(reversed(v)) for k, v in _pools().items()}
    assert [f["file_url"] for f in a] == [f["file_url"] for f in sample.draw(reordered, SEED)]


def test_draw_meets_coverage_rules():
    for seed in range(40):
        a = sample.draw(_pools(), seed)
        other = [f for f in a if f["group"] == "other"]
        existing = [f for f in a if f["group"] == "existing_meath"]
        assert sum(len(f["text"]) > 80_000 for f in a) >= 1
        assert sum(f["extractor"] == "tesseract" for f in a) >= 3
        assert max(Counter(f["public_body_id"] for f in other).values()) <= 2
        assert len({f["municipal_district"] for f in existing}) == 7


def test_draw_mixes_lengths_within_each_group():
    pools = _pools()
    a = sample.draw(pools, SEED)
    lengths = sorted(len(f["text"]) for f in pools["new_meath"])
    low, high = lengths[len(lengths) // 3], lengths[2 * len(lengths) // 3]
    chosen = [len(f["text"]) for f in a if f["group"] == "new_meath"]
    assert sum(n < low for n in chosen) >= 3
    assert sum(low <= n < high for n in chosen) >= 3
    assert sum(n >= high for n in chosen) >= 3


def test_draw_keeps_only_the_sample_fields():
    record = sample.draw(_pools(), SEED)[0]
    assert set(record) == {"group", "file_url", "public_body_id", "municipal_district",
                           "meeting_date", "link_text", "extractor", "text"}


def test_draw_excludes_tuning_files():
    tuned = json.loads((_SWEEP / "sample.json").read_text())["files"]
    trial = json.loads((_SWEEP / "meath_trial.json").read_text())["results"]
    banned = [tuned[0]["file_url"], trial[0]["file_url"]]
    for seed in range(40):
        pools = _pools()
        pools["existing_meath"] += [_file(url, 1511, "Navan") for url in banned]
        assert not set(banned) & {f["file_url"] for f in sample.draw(pools, seed)}


def test_draw_never_picks_a_url_twice():
    pools = _pools()
    pools["existing_meath"] += pools["existing_meath"]
    urls = [f["file_url"] for f in sample.draw(pools, SEED)]
    assert len(urls) == len(set(urls)) == 30


def test_draw_raises_when_too_few_ocr_files():
    pools = _pools(ocr_per_pool=0)
    pools["other"][1]["extractor"] = "tesseract"
    pools["other"][2]["extractor"] = "tesseract"
    with pytest.raises(ValueError, match="tesseract"):
        sample.draw(pools, SEED)


def test_draw_raises_when_no_chunked_file():
    pools = _pools()
    pools["other"] = [f for f in pools["other"] if len(f["text"]) <= 80_000]
    with pytest.raises(ValueError, match="80,000"):
        sample.draw(pools, SEED)


def test_draw_raises_when_a_district_is_missing():
    pools = _pools()
    pools["existing_meath"] = [f for f in pools["existing_meath"]
                               if f["municipal_district"] != "Trim"]
    with pytest.raises(ValueError, match="Trim"):
        sample.draw(pools, SEED)


def test_draw_raises_when_too_few_councils():
    pools = _pools()
    pools["other"] = [f for f in pools["other"] if f["public_body_id"] in (100, 101, 102)]
    with pytest.raises(ValueError, match="other"):
        sample.draw(pools, SEED)


def test_frozen_prompts_match_their_sources():
    sys.path.insert(0, str(_SWEEP))
    try:
        claude_haiku = _load(_SWEEP / "claude_haiku.py", "sweep_claude_haiku")
    finally:
        sys.path.remove(str(_SWEEP))
    assert PROMPTS["old"] == claude_haiku.OLD_PROMPT
    assert PROMPTS["new"] == process._SYSTEM_PROMPT
    assert len(PROMPTS["old"]) == 587
