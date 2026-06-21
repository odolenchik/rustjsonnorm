"""Run benchmarks and generate an updated README table.

Usage:
    python run_benchmarks.py          # run full benchmark, print results
    python run_benchmarks.py --json   # output as JSON for programmatic use
"""

import subprocess
import sys
import os
from pathlib import Path
import pytest


def get_available_test_functions():
    """Get list of available test function names in test_benchmarks.py."""
    tests = []
    
    class TestLister:
        def pytest_collection_modifyitems(self, items):
            for item in items:
                if isinstance(item, pytest.Function):
                    tests.append(item.name)
            # Exit early after collecting
            raise SystemExit(0)
    
    try:
        pytest.main(['--collect-only', '-q', 'test_benchmarks.py'], 
                   plugins=[TestLister()])
    except SystemExit:
        pass
    
    return tests


def generate_data():
    """Generate test data if it doesn't exist."""
    script = str(Path(__file__).parent / "generate_test_data.py")
    data_dir = str(Path(__file__).parent / "test_data")
    print(f"Generating test data in {data_dir}...")
    subprocess.run([sys.executable, script, data_dir], check=True)


def run_benchmark(test_names: list[str]):
    """Run specific benchmark tests and return parsed results."""
    # Determine number of rounds from environment variable
    min_rounds = os.environ.get("BENCH_ROUNDS", "10")
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        str(Path(__file__).parent / "test_benchmarks.py"),
        "-v",
        "--benchmark-only",
        f"--benchmark-min-rounds={min_rounds}",
        "--benchmark-warmup=False",
        "-k",
        " or ".join(test_names),
    ]

    print(f"\nRunning benchmarks: {', '.join(test_names)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout


def parse_benchmark_results(stdout: str):
    """Parse pytest-benchmark output into structured data."""
    lines = stdout.split('\n')
    results = {}
    # Find the header line
    header_idx = -1
    for i, line in enumerate(lines):
        if 'Name (time in us)' in line:
            header_idx = i
            break
    if header_idx == -1:
        # If we don't find the header, try to look for "Name (time in ms)"? but we expect us.
        return results
    # Skip the separator line (the line of dashes)
    i = header_idx + 2
    while i < len(lines):
        line = lines[i]
        # Stop when we hit another separator line or the legend
        if line.startswith('----------------------------------------------------------------') or 'Legend:' in line:
            break
        # Skip empty lines
        if not line.strip():
            i += 1
            continue
        # Split by whitespace
        parts = line.split()
        if len(parts) < 6:
            i += 1
            continue
        test_name = parts[0]
        # The Mean is the 6th element (index 5) in the split line
        mean_str = parts[5]
        try:
            mean_us = float(mean_str)
            mean_ms = mean_us / 1000.0  # convert to milliseconds
            results[test_name] = mean_ms
        except ValueError:
            pass
        i += 1
    return results


def update_readme_with_results(results: dict, readme_path: Path):
    """Update README.md with benchmark results table between markers."""
    try:
        readme_text = readme_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return

    start_marker = "<!-- BENCHMARK_RESULTS -->"
    end_marker = "<!-- /BENCHMARK_RESULTS -->"
    start_idx = readme_text.find(start_marker)
    end_idx = readme_text.find(end_marker)

    # Build markdown table
    lines = [
        "| Test | rustjsonnorm (ms) | pandas.json_normalize (ms) | Speedup |",
        "|------|-------------------|----------------------------|---------|",
    ]
    # We need to pair rust and pandas tests; we'll just list all tests with available data.
    # For simplicity, we'll list each test and if there is a counterpart we compute speedup.
    # We'll create a dict of test->time.
    # We'll produce rows for each test that contains 'rust' in name.
    rust_tests = {k: v for k, v in results.items() if "rust" in k.lower()}
    for test_name, rust_time in sorted(rust_tests.items()):
        # Derive pandas test name by replacing 'rust' with 'pandas' or similar.
        # Heuristic: replace 'rustjsonnorm' with 'pandas' or 'rust' with 'pandas'
        pandas_name = test_name.replace("rustjsonnorm", "pandas").replace("rust_", "pandas_")
        pandas_time = results.get(pandas_name)
        if pandas_time is not None and pandas_time > 0:
            speedup = pandas_time / rust_time
            speedup_str = f"{speedup:.2f}×"
        else:
            speedup_str = "N/A"
        # Format test name for display
        display_name = test_name
        lines.append(f"| {display_name} | {rust_time:.3f} | {pandas_time if pandas_time is not None else 'N/A'} | {speedup_str} |")

    table_md = "\n".join(lines)
    # Replace between markers
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        # Keep start marker, replace content, keep end marker
        before = readme_text[: start_idx + len(start_marker)]
        after = readme_text[end_idx:]
        new_text = before + "\n" + table_md + "\n" + after
    else:
        # If markers not found, append at end
        new_text = readme_text.rstrip() + "\n\n" + start_marker + "\n" + table_md + "\n" + end_marker + "\n"

    readme_path.write_text(new_text, encoding="utf-8")


def main():
    generate_data()

    # Get list of available test functions
    available_tests = set(get_available_test_functions())
    
    # Run symmetric benchmarks (both rust and pandas, same input)
    tests_to_run = [
        "test_normalize_one_rust_flat",
        "test_normalize_one_pandas_flat",
        "test_normalize_one_rust_nested_deep",
        "test_normalize_one_pandas_nested_deep",
        "test_normalize_one_rust_custom_sep",
        "test_normalize_one_pandas_custom_sep",
        "test_normalize_many_rust_small_symmetric",
        "test_normalize_many_pandas_small_symmetric",
        "test_normalize_many_rust_medium_symmetric",
        "test_normalize_many_pandas_medium_symmetric",
        "test_normalize_many_rust_large_symmetric",
        "test_normalize_many_pandas_large_symmetric",
        "test_normalize_many_rust_1m",
        "test_normalize_many_pandas_1m",
        "test_normalize_many_rust_custom_sep",
        "test_normalize_many_pandas_custom_sep",
        "test_stream_ndjson_rust_huge",
        "test_stream_ndjson_rust_corrupt_false",
        "test_stream_ndjson_rust_corrupt_true",
        "test_options_preserve_types",
        "test_options_max_depth",
    ]

    # Filter to only include tests that actually exist
    existing_tests_to_run = [test for test in tests_to_run if test in available_tests]
    missing_tests = [test for test in tests_to_run if test not in available_tests]
    
    if missing_tests:
        print(f"\nSkipping {len(missing_tests)} non-existent tests:")
        for test in missing_tests:
            print(f"  - {test}")
    
    if not existing_tests_to_run:
        print("\nNo existing tests to run!")
        return

    stdout = run_benchmark(existing_tests_to_run)
    results = parse_benchmark_results(stdout)

    print("\n" + "=" * 60)
    print("BENCHMARK RESULTS")
    print("=" * 60)
    for name, value in sorted(results.items()):
        print(f"  {name}: {value:.3f} ms")

    # Update README
    readme_path = Path(__file__).parent.parent / "README.md"
    update_readme_with_results(results, readme_path)
    print(f"Updated {readme_path} with benchmark results.")


if __name__ == "__main__":
    main()
