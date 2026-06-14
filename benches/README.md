# Benchmarks: rustjsonnorm vs pandas.json_normalize

Run with: `python3 benches/benchmarks.py`

## Results (2026-06-12)

### Detailed per-suite benchmark (all suites combined, 5 runs each)

| Suite | pandas (ms) | rust-types (ms) | rust-str (ms) | types↑ | str↑ |
|---|---:|---:|---:|---:|---:|
| flat_10k | 65.96 | 40.97 | 39.96 | 1.6x | 1.7x |
| nested_5k | 13.61 | 8.44 | 6.78 | 1.6x | 2.0x |
| deep_2k | 5.19 | 1.81 | 1.58 | 2.9x | 3.3x |
| arrays_3k | 5.70 | 19.77 | 17.05 | 0.3x | 0.3x |
| hybrid_3k | 8.94 | 8.38 | 6.55 | 1.1x | 1.4x |
| **TOTAL** | **99.41** | **79.37** | **71.92** | **1.3x** | **1.4x** |

### NDJSON streaming (10k rows from disk)

- pandas.json_normalize: 166.30 ms
- rustjsonnorm.stream_ndjson: 45.86 ms → **3.6x faster**

### JSON serialization overhead

- `json.dumps` (all 10k rows): 32.31 ms
- rustjsonnorm parse+flatten (str, no types): 42.79 ms
- Total round-trip: 75.10 ms

## Key findings

1. **Deep nesting — biggest win**: Rust is ~3x faster for deeply nested JSON because simd-json's zero-copy parsing avoids pandas' recursive Python-level dict traversal.
2. **Flat/nested objects — solid win**: 1.6–2.9x speedup on flat and moderately-nested data. Rayon parallelism helps with large batches.
3. **Arrays are a bottleneck for Rust**: `pd.json_normalize` handles arrays natively via its internal C code. Rust converts arrays to string keys like `a[0][1]`, which is slower for wide arrays (e.g., 30+ elements). This is the one scenario where pandas wins by ~3x.
4. **NDJSON streaming — clear win**: 3.6x faster because rustjsonnorm streams line-by-line without loading the entire file into memory, while pandas reads all lines first.
5. **`preserve_types=False` is slightly faster** than `preserve_types=True` (string-only mode avoids GIL overhead from creating Python objects).

## Test data suites

| Name | Rows | Description |
|---|---:|---|
| flat_10k | 10,000 | Flat dicts with ~22 keys each |
| nested_5k | 5,000 | Two levels of nesting + arrays |
| deep_2k | 2,000 | Three levels of nesting (company → department → team) |
| arrays_3k | 3,000 | Objects with long numeric arrays (30 elements) |
| hybrid_3k | 3,000 | Mix: flat fields + nested objects + short arrays |
