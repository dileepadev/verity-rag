from pathlib import Path

from verity_rag.llm.cache import CachedResponse, DiskCache, cache_key
from verity_rag.llm.usage import Usage

REQUEST: dict[str, object] = {
    "base_url": "https://llm.test/v1",
    "model": "m",
    "temperature": 0.0,
    "messages": [],
}


def test_key_is_stable_and_ignores_dict_order() -> None:
    reordered = dict(reversed(list(REQUEST.items())))

    assert cache_key(REQUEST) == cache_key(reordered)
    assert len(cache_key(REQUEST)) == 64


def test_key_changes_when_any_field_changes() -> None:
    changes: list[dict[str, object]] = [
        {"base_url": "https://other.test/v1"},
        {"model": "m2"},
        {"temperature": 0.5},
        {"messages": [{"role": "user", "content": "hi"}]},
        {"reasoning_effort": "low"},
    ]

    keys = {cache_key({**REQUEST, **change}) for change in changes}

    assert len(keys) == len(changes)
    assert cache_key(REQUEST) not in keys


def test_put_then_get_round_trips(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    response = CachedResponse("Age 55 [S1].", "stop", Usage(100, 20, 5))

    cache.put("ab" + "0" * 62, response)

    assert cache.get("ab" + "0" * 62) == response
    assert (tmp_path / "ab" / ("ab" + "0" * 62 + ".json")).is_file()


def test_round_trips_without_usage(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    response = CachedResponse("Hi", "stop", None)

    cache.put("cd" + "0" * 62, response)

    assert cache.get("cd" + "0" * 62) == response


def test_missing_entry_is_none(tmp_path: Path) -> None:
    assert DiskCache(tmp_path).get("ef" + "0" * 62) is None


def test_unreadable_entry_is_a_miss(tmp_path: Path) -> None:
    key = "12" + "0" * 62
    path = tmp_path / "12" / f"{key}.json"
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")

    assert DiskCache(tmp_path).get(key) is None
