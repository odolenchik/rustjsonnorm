# rustjsonnorm v0.2.5

Ultra-fast JSON normalization in Rust, exposed as a Python package. Drop-in replacement for `pandas.json_normalize` — up to **4.3x faster** at scale.

## Install

```bash
pip install rustjsonnorm
```

Python 3.8+. No build tools required — pre-built wheels for Linux/macOS/Windows.

## Usage

### Single object

Flatten a nested JSON string into dot-notation key-value pairs:

```python
import rustjsonnorm as fjn

# Default format: uses square brackets for array indices
result = fjn.normalize_one('{"user": {"tags": ["Ivan", "Moscow"]}}')
# {'user.tags[0]: 'Ivan', 'user.tags[1]': 'Moscow'}

# Underscore format: replaces brackets with underscore
result = fjn.normalize_one(
    '{"user": {"tags": ["Ivan", "Moscow"]}}',
    array_prefix="_",
    array_suffix=""
)
# {'user.tags_0: 'Ivan', 'user.tags_1': 'Moscow'}

# Dot format: uses dot separator for array indices
result = fjn.normalize_one(
    '{"user": {"tags": ["Ivan", "Moscow"]}}',
    array_prefix=".",
    array_suffix=""
)
# {'user.tags.0: 'Ivan', 'user.tags.1': 'Moscow'}
```

### Batch (parallel)

Process thousands of JSON strings in parallel across all CPU cores:

```python
json_strings = [
    '{"id": 1, "tags": ["a", "b"]}',
    '{"id": 2, "tags": ["c", "d"]}',
]

# Default format: uses square brackets for array indices
results = fjn.normalize_many(json_strings)
# [{'id': '1', 'tags[0]': 'a', 'tags[1]': 'b'},
#  {'id': '2', 'tags[0]': 'c', 'tags[1]': 'd'}]

# Underscore format: replaces brackets with underscore
results = fjn.normalize_many(
    json_strings,
    array_prefix="_",
    array_suffix=""
)
# [{'id': '1', 'tags_0': 'a', 'tags_1': 'b'},
#  {'id': '2', 'tags_0': 'c', 'tags_1': 'd'}]

# Dot format: uses dot separator for array indices
results = fjn.normalize_many(
    json_strings,
    array_prefix=".",
    array_suffix=""
)
# [{'id': '1', 'tags.0': 'a', 'tags.1': 'b'},
#  {'id': '2', 'tags.0': 'c', 'tags.1': 'd'}]
```

### Stream NDJSON files

Process line-delimited JSON files lazily without loading into memory:

```python
for row in fjn.stream_ndjson("large_file.ndjson"):
    process(row)  # yields flattened dicts one at a time
```

## API Reference

| Function | Description |
|---|---|
| `normalize_one(json_input, sep=".", array_prefix="[", array_suffix="]", max_depth=100, meta_prefix="", record_prefix="")` | Flatten a single JSON string or bytes to a dict. Top-level must be an object. Accepts `str` or `bytes`. |
| `normalize_many(json_inputs, ...options)` | Parallel batch flatten. Accepts a list of strings or bytes per item. Returns list of dicts in input order. |
| `stream_ndjson(filepath, ...options)` | Iterator that yields flattened dicts from a NDJSON file line-by-line. |

### Options (all functions)

| Parameter | Default | Description |
|---|---|---|
| `sep` | `"."` | Separator between nested keys |
| `array_prefix` | `"["` | Opening bracket for array indices. To use underscore notation (e.g., `tags_0`), set to `"_"`. To use dot notation (e.g., `tags.0`), set to `"."`. |
| `array_suffix` | `"]"` | Closing bracket for array indices. To use underscore or dot notation, set to `""` (empty string). |
| `max_depth` | `100` | Stop recursing at this depth (leaf values returned as-is, respecting preserve_types) |
| `preserve_types` | `True` | Numeric and boolean JSON values are returned as native Python types (`int`, `float`, `bool`). `null` becomes `None`. Set to `False` for string-only mode (max performance). |
| `meta_prefix` | `""` | Prefix added to metadata field names (when using `meta` parameter in `normalize_one` and `normalize_many`). |
| `record_prefix` | `""` | Prefix added to record field names (when using `record_path` parameter in `normalize_one` and `normalize_many`). | |

### Example: preserve original types

```python
result = fjn.normalize_one(
    '{"age": 30, "active": true, "score": 95.5}',
    preserve_types=True,
)
# {'age': 30, 'active': True, 'score': 95.5}
# types are int, bool, float — not strings
```

### Example: custom separator and depth limit

```python
result = fjn.normalize_one(
    '{"a": {"b": {"c": 42}}}',
    sep="/",
    max_depth=2,
)
# {'a/b': '42'}  — stops before reaching "c" at depth 3
```

### Example: using meta_prefix and record_prefix

```python
import rustjsonnorm as fjn

# Using meta_prefix to prefix metadata fields
result = fjn.normalize_one(
    '{"user": {"name": "John"}, "version": "1.0"}',
    meta=["version"],
    meta_prefix="cfg_"
)
# {'user.name': 'John', 'cfg_version': '1.0'}

# Using record_prefix to prefix record fields when using record_path
result = fjn.normalize_one(
    '{"user": {"name": "John", "details": {"age": 30}}}',
    record_path=["user", "details"],
    record_prefix="usr_"
)
# {'usr_name': 'John', 'usr_age': 30}

# Using both together
result = fjn.normalize_one(
    '{"user": {"name": "John"}, "version": "1.0"}',
    meta=["version"],
    meta_prefix="cfg_",
    record_path=["user"],
    record_prefix="usr_"
)
# {'usr_name': 'John', 'cfg_version': '1.0'}
```

## Performance

Benchmarks run on a modern Linux machine (AMD Ryzen 5 5600X / 12 cores). Both rustjsonnorm and pandas receive **identical input** — raw JSON strings. For pandas, `json.loads()` is called first so the comparison is fair. All benchmarks use `pytest-benchmark` with ≥5 rounds per test; results are medians of multiple runs.


### Performance

Benchmarks run on a modern Linux machine (AMD Ryzen 5 5600X / 12 cores). Both rustjsonnorm and pandas receive
**identical input** — raw JSON strings. For pandas, `json.loads()` is called first so the comparison is fair.
All benchmarks use `pytest-benchmark` with ≥5 rounds per test; results are medians of multiple runs.

For the most up-to-date benchmark numbers, see the automatically generated table at the end of this document.

### How to run benchmarks locally

```bash
pip install pytest pytest-benchmark pandas numpy

# Generate test data and run full benchmark suite
cd benchmarks && python generate_test_data.py test_data
python -m pytest test_benchmarks.py --benchmark-only \
    --benchmark-min-rounds=5 --benchmark-warmup=False -v

# Single-threaded (algorithmic comparison)
RAYON_NUM_THREADS=1 python -m pytest test_benchmarks.py --benchmark-only \
    --benchmark-min-rounds=5 --benchmark-warmup=False -v -k "singlethread"
```

## How it works

The library is written in Rust and uses three key crates:

- **[simd-json](https://crates.io/crates/simd-json)** — SIMD-accelerated JSON parsing (Google's simdjson backend)
- **[rayon](https://crates.io/crates/rayon)** — data-parallel iterators for multi-core batch processing
- **[indexmap](https://crates.io/crates/indexmap)** — insertion-order-preserving hash map

The Rust crate compiles to a C-compatible shared library (`cdylib`) and is exposed via PyO3. Release builds use LTO + opt-level 3.

## API Reference — stream_ndjson strict mode

| Parameter | Default | Description |
|---|---|---|
| `strict` | `False` | When `True`, raises `ValueError` on malformed lines with line number and error message. When `False` (default), silently skips bad lines for backwards compatibility. |

Example:

```python
# Strict mode — raises ValueError on first bad line
for row in fjn.stream_ndjson("data.ndjson", strict=True):
    process(row)
```

## Test suite

```bash
pytest tests/
```

50+ tests covering primitives, arrays, nested objects, unicode, custom options, depth limits, parallel ordering, streaming, strict-mode error handling, bytes input, and type preservation.

## License

MIT

Keywords: json normalize, flatten nested json, simd json, fast json parser, parallel json processing, pandas replacement, rust python binding, ndjson stream

<!-- BENCHMARK_RESULTS -->
| Test | rustjsonnorm (ms) | pandas.json_normalize (ms) | Speedup |
|------|-------------------|----------------------------|---------|
| test_normalize_many_rust_small_symmetric | 0.262 | N/A | N/A |
| test_normalize_one_rust_flat | 0.004 | 0.4628078 | 106.26× |
| test_normalize_one_rust_nested_deep | 0.525 | N/A | N/A |
<!-- /BENCHMARK_RESULTS -->
