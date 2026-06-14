"""Advanced tests for large JSON, memory leaks, and race conditions."""

import gc
import threading
import tracemalloc

import pytest
import rustjsonnorm as fjn


# ── Large JSON / stress tests ───────────────────────────────────────────

def test_normalize_many_large_batch():
    """normalize_many with 10,000 items — verifies parallel processing works."""
    batch = [f'{{"id": {i}, "name": "user{i}", "active": true}}' for i in range(10_000)]
    result = fjn.normalize_many(batch)
    assert len(result) == 10_000
    assert result[0]["id"] == 0
    assert result[9999]["name"] == "user9999"


def test_normalize_one_large_object():
    """A single JSON object with many keys — should not OOM or hang."""
    parts = ",".join(f'"field{i}": {i}' for i in range(5_000))
    json_str = "{" + parts + "}"
    result = fjn.normalize_one(json_str)
    assert len(result) == 5_000


def test_normalize_many_large_objects():
    """Batch of large objects — each with 100 keys, 500 items."""
    batch = []
    for _ in range(500):
        fields = ",".join(f'"k{i}":{i}' for i in range(100))
        batch.append("{" + fields + "}")
    result = fjn.normalize_many(batch)
    assert len(result) == 500
    assert len(result[0]) == 100


def test_normalize_one_deeply_nested():
    """Deeply nested structure (max_depth default=100)."""
    deep = '{"a":' * 90 + '"leaf"' + '}' * 90
    result = fjn.normalize_one(deep)
    assert isinstance(result, dict)


def test_stream_ndjson_large_file(tmp_path):
    """Stream NDJSON file with many lines."""
    filepath = tmp_path / "large.ndjson"
    with open(filepath, "w") as f:
        for i in range(5_000):
            f.write(f'{{"id": {i}, "value": "item{i}"}}\n')

    count = 0
    for doc in fjn.stream_ndjson(str(filepath)):
        assert "id" in doc
        count += 1
    assert count == 5_000


def test_normalize_many_unicode_batch():
    """Batch with unicode strings — ensures UTF-8 handling at scale."""
    batch = [f'{{"text": "こんにちは世界{i}"}}' for i in range(1_000)]
    result = fjn.normalize_many(batch)
    assert len(result) == 1_000


def test_normalize_one_mixed_types_array():
    """Array with mixed types (int, string, bool, null, float)."""
    json_str = '{"arr": [1, "two", true, null, 3.14, false, -5, 0]}'
    result = fjn.normalize_one(json_str)
    assert len(result) == 8


def test_normalize_many_empty_strings():
    """Batch with empty string values."""
    batch = [f'{{"val": ""}}' for _ in range(1_000)]
    result = fjn.normalize_many(batch)
    assert len(result) == 1_000
    assert all(r["val"] == "" for r in result)


def test_normalize_one_special_json_numbers():
    """Edge-case number formats."""
    result = fjn.normalize_one('{"a": 1e5, "b": -2.5E-10}', preserve_types=False)
    assert len(result) == 2
    result = fjn.normalize_one('{"a": 0, "b": 0.0}', preserve_types=True)
    assert len(result) == 2


# ── Memory leak tests ───────────────────────────────────────────────────

def test_no_memory_leak_normalize_many():
    """Running normalize_many many times should not grow memory unboundedly."""
    fields = ",".join(f'"field{i}":{i}' for i in range(100))
    obj = "{" + fields + "}"

    tracemalloc.start()
    initial_snapshot = tracemalloc.take_snapshot()

    iterations = 200
    for _ in range(iterations):
        batch = [obj] * 50
        result = fjn.normalize_many(batch)
        del result
        gc.collect()

    snapshot = tracemalloc.take_snapshot()
    tracemalloc.stop()

    initial_lines = {s.traceback: s.size for s in initial_snapshot.statistics("lineno")}
    current_lines = {s.traceback: s.size for s in snapshot.statistics("lineno")}

    total_growth = sum(
        max(0, current_lines.get(tb, 0) - initial_lines.get(tb, 0))
        for tb in set(current_lines.keys()) | set(initial_lines.keys())
    )
    assert total_growth < 5 * 1024 * 1024, f"Memory grew by {total_growth / 1024 / 1024:.1f}MB after {iterations} iterations"


def test_no_memory_leak_stream_ndjson(tmp_path):
    """Streaming NDJSON repeatedly should not leak memory."""
    filepath = tmp_path / "stream.ndjson"
    with open(filepath, "w") as f:
        for i in range(1_000):
            fields = ",".join(f'"k{j}":{j}' for j in range(50))
            f.write("{" + fields + "}\n")

    tracemalloc.start()
    initial_snapshot = tracemalloc.take_snapshot()

    iterations = 100
    for _ in range(iterations):
        count = sum(1 for _ in fjn.stream_ndjson(str(filepath)))
        gc.collect()

    snapshot = tracemalloc.take_snapshot()
    tracemalloc.stop()

    initial_lines = {s.traceback: s.size for s in initial_snapshot.statistics("lineno")}
    current_lines = {s.traceback: s.size for s in snapshot.statistics("lineno")}

    total_growth = sum(
        max(0, current_lines.get(tb, 0) - initial_lines.get(tb, 0))
        for tb in set(current_lines.keys()) | set(initial_lines.keys())
    )
    assert total_growth < 5 * 1024 * 1024, f"Memory grew by {total_growth / 1024 / 1024:.1f}MB after {iterations} stream iterations"


def test_no_memory_leak_normalize_one():
    """Repeated normalize_one calls should not leak."""
    fields = ",".join(f'"k{i}":{i}' for i in range(50))
    json_str = "{" + fields + "}"

    tracemalloc.start()
    initial_snapshot = tracemalloc.take_snapshot()

    for _ in range(10_000):
        result = fjn.normalize_one(json_str)
        del result
        gc.collect()

    snapshot = tracemalloc.take_snapshot()
    tracemalloc.stop()

    initial_lines = {s.traceback: s.size for s in initial_snapshot.statistics("lineno")}
    current_lines = {s.traceback: s.size for s in snapshot.statistics("lineno")}

    total_growth = sum(
        max(0, current_lines.get(tb, 0) - initial_lines.get(tb, 0))
        for tb in set(current_lines.keys()) | set(initial_lines.keys())
    )
    assert total_growth < 5 * 1024 * 1024, f"Memory grew by {total_growth / 1024 / 1024:.1f}MB after 10k normalize_one calls"


# ── Race condition / parallel stress tests ───────────────────────────────

def test_normalize_many_parallel_stress():
    """normalize_many with large batch — verifies rayon parallelism works."""
    n = 5_000
    batch = [f'{{"id": {i}, "value": "item{i}", "active": {str(i % 2 == 0).lower()}}}' for i in range(n)]

    result = fjn.normalize_many(batch)
    assert len(result) == n

    for i, item in enumerate(result):
        assert item["id"] == i, f"Item {i}: expected id={i}, got {item.get('id')}"


def test_normalize_many_thread_safety():
    """Multiple threads calling normalize_many concurrently."""
    results = []
    errors = []
    n_threads = 8
    items_per_thread = 1_000

    def worker(thread_id):
        try:
            batch = [f'{{"tid": {thread_id}, "idx": {i}, "data": "t{thread_id}_i{i}"}}' for i in range(items_per_thread)]
            result = fjn.normalize_many(batch)
            results.append((thread_id, len(result)))
        except Exception as e:
            errors.append((thread_id, str(e)))

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert len(errors) == 0, f"Thread errors: {errors}"
    assert len(results) == n_threads
    total = sum(r[1] for r in results)
    assert total == n_threads * items_per_thread


def test_normalize_one_concurrent():
    """Multiple threads calling normalize_one concurrently."""
    errors = []

    def worker(i):
        try:
            json_str = f'{{"thread": {i}, "data": {"true" if i % 2 == 0 else "false"}}}'
            result = fjn.normalize_one(json_str)
            assert result["thread"] == i
        except Exception as e:
            errors.append((i, str(e)))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    assert len(errors) == 0, f"Concurrent errors: {errors}"


def test_normalize_many_with_bytes_input():
    """normalize_many with bytes input (not strings)."""
    batch = [b'{"id": ' + str(i).encode() + b', "active": true}' for i in range(1_000)]
    result = fjn.normalize_many(batch)
    assert len(result) == 1_000


def test_normalize_one_preserve_types_with_bytes():
    """normalize_one with bytes input and preserve_types."""
    json_bytes = b'{"id": 42, "name": "test", "active": true}'
    result = fjn.normalize_one(json_bytes)
    assert isinstance(result["id"], int)
    assert result["id"] == 42


def test_stream_ndjson_malformed_large_file(tmp_path):
    """Stream large NDJSON with occasional malformed lines (non-strict mode)."""
    filepath = tmp_path / "mixed.ndjson"
    with open(filepath, "w") as f:
        for i in range(5_000):
            if i % 100 == 0:
                f.write("this is not valid json\n")
            else:
                f.write(f'{{"id": {i}}}\n')

    count = 0
    for doc in fjn.stream_ndjson(str(filepath)):
        assert "id" in doc
        count += 1
    expected_valid = 5_000 - (5_000 // 100)
    assert count == expected_valid


def test_normalize_many_mixed_str_bytes():
    """Batch with mixed str and bytes inputs."""
    batch = [
        '{"a": 1}',
        b'{"b": 2}',
        '{"c": 3}',
        b'{"d": 4}',
    ]
    result = fjn.normalize_many(batch)
    assert len(result) == 4


def test_normalize_one_invalid_type():
    """normalize_one with unsupported input type should raise TypeError."""
    with pytest.raises(TypeError):
        fjn.normalize_one(123)

    with pytest.raises(TypeError):
        fjn.normalize_one(["array"])


def test_normalize_many_invalid_item_type():
    """normalize_many with invalid item type should raise TypeError."""
    batch = [
        '{"a": 1}',
        None,
    ]
    with pytest.raises(TypeError):
        fjn.normalize_many(batch)
