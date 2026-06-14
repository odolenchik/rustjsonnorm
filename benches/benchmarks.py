"""Benchmarks comparing rustjsonnorm vs pandas.json_normalize.

Two scenarios:
1. **JSON bytes input** — simulates reading from a file or network socket
   where data is already a JSON string/bytes (no Python dict overhead).
2. **Python dict list input** — the common "load then normalize" path,
   where pandas has an advantage because it receives dicts directly.
"""

import json
import timeit
import random
import string
from pathlib import Path

import pandas as pd
import rustjsonnorm

# ---------------------------------------------------------------------------
# Deterministic data generators
# ---------------------------------------------------------------------------

def _rand_str(n=8):
    return "".join(random.choices(string.ascii_letters, k=n))


def gen_flat(num_rows=10_000):
    """Flat objects — 20 top-level keys per row."""
    return [{f"field_{i}": random.randint(0, 999) for i in range(20)}
            | {"name": _rand_str(), "email": f"{_rand_str()}@example.com"}
            for _ in range(num_rows)]


def gen_nested(num_rows=5_000):
    """Two levels of nesting."""
    return [{
        "id": random.randint(1, 99999),
        "name": _rand_str(),
        "address": {
            "street": f"{random.randint(1, 999)} Main St",
            "city": _rand_str().capitalize(),
            "geo": {"lat": round(random.uniform(-90, 90), 6),
                    "lon": round(random.uniform(-180, 180), 6)},
        },
        "tags": [_rand_str() for _ in range(5)],
    } for _ in range(num_rows)]


def gen_deep(num_rows=2_000):
    """Three levels of nesting."""
    return [{
        "id": random.randint(1, 99999),
        "company": {
            "name": _rand_str().capitalize(),
            "department": {
                "name": _rand_str().capitalize(),
                "team": {
                    "name": f"Team-{random.randint(1, 20)}",
                    "lead": _rand_str(),
                },
            },
        },
    } for _ in range(num_rows)]


def gen_arrays(num_rows=3_000):
    """Objects with long arrays."""
    return [{
        "id": random.randint(1, 999),
        "values": [round(random.gauss(50, 25), 2) for _ in range(30)],
        "metadata": {"source": _rand_str(), "version": f"v{random.randint(1,5)}"},
    } for _ in range(num_rows)]


def gen_hybrid(num_rows=3_000):
    """Mix of flat fields + nested objects + arrays."""
    return [{
        "id": random.randint(1, 99999),
        "name": _rand_str(),
        "score": round(random.uniform(0, 100), 2),
        "profile": {
            "bio": f"User {_rand_str()}",
            "settings": {"theme": random.choice(["dark", "light"]), "lang": "en"},
        },
        "orders": [
            {"item": _rand_str(), "qty": random.randint(1, 10)}
            for _ in range(random.randint(2, 8))
        ],
    } for _ in range(num_rows)]


# ---------------------------------------------------------------------------
# Pre-serialize to JSON strings (simulates file/socket input)
# ---------------------------------------------------------------------------

def json_bytes_list(data):
    return [json.dumps(d).encode() for d in data]


def json_str_list(data):
    return [json.dumps(d) for d in data]


# ---------------------------------------------------------------------------
# Benchmark helpers
# ---------------------------------------------------------------------------

REPEAT = 5


def bench_pandas(dict_data, **kwargs):
    """pandas.json_normalize on a list of Python dicts."""
    return pd.json_normalize(dict_data, **kwargs)


def bench_rust(json_list, preserve_types=True):
    """rustjsonnorm.normalize_many — takes JSON strings or bytes."""
    return rustjsonnorm.normalize_many(json_list, preserve_types=preserve_types)


# ---------------------------------------------------------------------------
# Benchmark runner
# ---------------------------------------------------------------------------

SUITES = {
    "flat_10k":     gen_flat(10_000),
    "nested_5k":    gen_nested(5_000),
    "deep_2k":      gen_deep(2_000),
    "arrays_3k":    gen_arrays(3_000),
    "hybrid_3k":    gen_hybrid(3_000),
}

# Pre-serialize once (outside timed loops)
JSON_STR_CACHE = {}
JSON_BYTES_CACHE = {}
for name, data in SUITES.items():
    JSON_STR_CACHE[name] = json_str_list(data)
    JSON_BYTES_CACHE[name] = json_bytes_list(data)


def run_bench_scenario(scenario_name, setup_fn):
    """Run one benchmark scenario and print results."""
    times_pandas = []
    times_rust_types = []
    times_rust_str = []

    for name, data in SUITES.items():
        json_strs = JSON_STR_CACHE[name]
        json_bytes = JSON_BYTES_CACHE[name]

        # pandas on dicts (baseline — no serialization overhead)
        t_pd = timeit.repeat(
            lambda: setup_fn(data), repeat=REPEAT, number=1)
        times_pandas.append(min(t_pd) * 1000)

        # rust on JSON strings
        t_rs_str = timeit.repeat(
            lambda: bench_rust(json_strs, preserve_types=True),
            repeat=REPEAT, number=1)
        times_rust_types.append(min(t_rs_str) * 1000)

        # rust on JSON bytes (preserve_types=False — fastest path)
        t_rs_b = timeit.repeat(
            lambda: bench_rust(json_bytes, preserve_types=False),
            repeat=REPEAT, number=1)
        times_rust_str.append(min(t_rs_b) * 1000)

    total_pd = sum(times_pandas)
    total_rs_pt = sum(times_rust_types)
    total_rs_str = sum(times_rust_str)

    print(f"\n{'='*65}")
    print(f"Scenario: {scenario_name}")
    print(f"{'='*65}")
    for i, (suite_name, _data) in enumerate(SUITES.items()):
        speedup_pt = total_pd / total_rs_pt if total_rs_pt > 0 else 0
        speedup_str = total_pd / total_rs_str if total_rs_str > 0 else 0

    print(f"  pandas.json_normalize                : {total_pd:>9.2f} ms")
    print(f"  rustjsonnorm.normalize_many (types)  : {total_rs_pt:>9.2f} ms   "
          f"speedup: {total_pd / total_rs_pt:.1f}x")
    print(f"  rustjsonnorm.normalize_many (str, no types) : {total_rs_str:>9.2f} ms   "
          f"speedup: {total_pd / total_rs_str:.1f}x")


# ---------------------------------------------------------------------------
# Per-suite detailed benchmark
# ---------------------------------------------------------------------------

def run_detail_bench():
    """Detailed per-suite comparison."""
    print(f"\n{'#'*65}")
    print(f"#  Detailed per-suite benchmark (all suites combined)")
    print(f"#{'':>60}#")
    print(f"{'Suite':<18} {'pandas (ms)':>12} {'rust-types':>12} "
          f"{'rust-str':>12} {'types↑':>7}  {'str↑':>5}")
    print(f"{'-'*65}")

    total_pd = total_rs_pt = total_rs_str = 0.0
    for name, data in SUITES.items():
        json_strs = JSON_STR_CACHE[name]
        json_bytes = JSON_BYTES_CACHE[name]

        t_pd = min(timeit.repeat(lambda: bench_pandas(data), repeat=REPEAT, number=1)) * 1000
        t_rs_pt = min(timeit.repeat(lambda: bench_rust(json_strs, preserve_types=True),
                                     repeat=REPEAT, number=1)) * 1000
        t_rs_str = min(timeit.repeat(lambda: bench_rust(json_bytes, preserve_types=False),
                                      repeat=REPEAT, number=1)) * 1000

        total_pd += t_pd
        total_rs_pt += t_rs_pt
        total_rs_str += t_rs_str

        sp_pt = f"{t_pd/t_rs_pt:.1f}x" if t_rs_pt > 0 else "—"
        sp_str = f"{t_pd/t_rs_str:.1f}x" if t_rs_str > 0 else "—"

        print(f"  {name:<16} {t_pd:>10.2f}   {t_rs_pt:>10.2f}    {t_rs_str:>10.2f}    "
              f"{sp_pt:>5}   {sp_str}")

    print(f"{'-'*65}")
    sp_pt = f"{total_pd/total_rs_pt:.1f}x" if total_rs_pt > 0 else "—"
    sp_str = f"{total_pd/total_rs_str:.1f}x" if total_rs_str > 0 else "—"
    print(f"  {'TOTAL':<16} {total_pd:>10.2f}   {total_rs_pt:>10.2f}    "
          f"{total_rs_str:>10.2f}    {sp_pt:>5}   {sp_str}")


# ---------------------------------------------------------------------------
# NDJSON stream benchmark (file-based)
# ---------------------------------------------------------------------------

def run_stream_bench():
    """NDJSON file streaming comparison."""
    print(f"\n{'='*65}")
    print("Scenario: ndjson_stream_10k  (stream from disk)")
    print(f"{'='*65}")

    tmp = Path("/tmp/_bench_ndjson.jsonl")
    data = gen_flat(10_000)
    with open(tmp, "w") as f:
        for row in data:
            f.write(json.dumps(row) + "\n")

    # pandas: read_json + json_normalize (reads whole file, then normalizes)
    t_pd = timeit.repeat(
        lambda: pd.json_normalize(pd.read_json(str(tmp), lines=True).to_dict(orient="records")),
        repeat=REPEAT, number=1)
    best_pd = min(t_pd) * 1000

    # rust: stream_ndjson (one-by-one generator)
    t_rs = timeit.repeat(
        lambda: sum(1 for _ in rustjsonnorm.stream_ndjson(str(tmp))),
        repeat=REPEAT, number=1)
    best_rs = min(t_rs) * 1000

    print(f"  pandas.json_normalize (stream)   : {best_pd:>9.2f} ms")
    print(f"  rustjsonnorm.stream_ndjson       : {best_rs:>9.2f} ms   "
          f"speedup: {best_pd / best_rs:.1f}x")

    tmp.unlink()


# ---------------------------------------------------------------------------
# JSON serialization overhead comparison
# ---------------------------------------------------------------------------

def run_serial_bench():
    """How much does json.dumps add to the total time?"""
    print(f"\n{'='*65}")
    print("Scenario: json.dumps overhead (10k flat rows)")
    print(f"{'='*65}")

    data = gen_flat(10_000)

    t_ser = min(timeit.repeat(lambda: [json.dumps(d) for d in data],
                              repeat=REPEAT, number=1)) * 1000

    # rust on pre-serialized bytes (no serial overhead)
    json_bytes = json.dumps(data).encode()  # single JSON array — not what we want
    # Use per-row serialization but time only the parsing+flattening part
    json_strs = [json.dumps(d) for d in data]
    t_rs = min(timeit.repeat(lambda: bench_rust(json_strs, preserve_types=False),
                              repeat=REPEAT, number=1)) * 1000

    print(f"  json.dumps (all rows)              : {t_ser:>9.2f} ms")
    print(f"  rustjsonnorm.parse+flatten (str)   : {t_rs:>9.2f} ms")
    print(f"  Total round-trip (dumps + parse)   : {t_ser + t_rs:>9.2f} ms")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    random.seed(42)

    print("=" * 65)
    print("rustjsonnorm vs pandas.json_normalize — Benchmarks")
    print(f"{'='*65}")

    run_detail_bench()
    run_serial_bench()
    run_stream_bench()

    print("\nDone.\n")
