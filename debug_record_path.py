#!/usr/bin/env python3

import rustjsonnorm as fjn
import json

print("Debugging record_path...")

# Test data
data_with_records = {
    "results": [
        {"id": 1, "name": "Alice", "score": 95},
        {"id": 2, "name": "Bob", "score": 87}
    ],
    "metadata": {"version": "1.0"}
}

print("Input data:")
print(json.dumps(data_with_records, indent=2))

# Test 1: Normalize the whole object (no record_path)
print("\n=== Test 1: Normalize whole object ===")
try:
    result = fjn.normalize_one(data_with_records)
    print("Result:", result)
except Exception as e:
    print("Error:", e)
    import traceback
    traceback.print_exc()

# Test 2: Normalize with record_path
print("\n=== Test 2: Normalize with record_path ===")
try:
    result = fjn.normalize_one(
        data_with_records,
        record_path="results"
    )
    print("Result:", result)
except Exception as e:
    print("Error:", e)
    import traceback
    traceback.print_exc()

# Test 3: Normalize with record_path and meta
print("\n=== Test 3: Normalize with record_path and meta ===")
try:
    result = fjn.normalize_one(
        data_with_records,
        record_path="results",
        meta="metadata.version"
    )
    print("Result:", result)
except Exception as e:
    print("Error:", e)
    import traceback
    traceback.print_exc()

# Test 4: Test with JSON string instead of dict
print("\n=== Test 4: Test with JSON string ===")
json_str = json.dumps(data_with_records)
print("JSON string:", json_str)
try:
    result = fjn.normalize_one(
        json_str,
        record_path="results"
    )
    print("Result:", result)
except Exception as e:
    print("Error:", e)
    import traceback
    traceback.print_exc()