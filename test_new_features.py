#!/usr/bin/env python3

import rustjsonnorm as fjn
import json

print("Testing new features...")

# Test 1: Accepting Python dict objects
print("\n1. Testing dict input:")
data = {"user": {"name": "John", "age": 30, "tags": ["developer", "python"]}}
result = fjn.normalize_one(data)
print(f"Input: {data}")
print(f"Output: {result}")

# Test 2: Dict input with preserve_types=False
print("\n2. Testing dict input with preserve_types=False:")
result2 = fjn.normalize_one(data, preserve_types=False)
print(f"Input: {data}")
print(f"Output: {result2}")

# Test 3: record_path parameter
print("\n3. Testing record_path:")
data_with_records = {
    "results": [
        {"id": 1, "name": "Alice", "scores": [85, 92]},
        {"id": 2, "name": "Bob", "scores": [78, 88]}
    ],
    "metadata": {"version": "1.0", "timestamp": "2023-01-01"}
}
result3 = fjn.normalize_one(
    data_with_records,
    record_path="results",
    meta="metadata.version,metadata.timestamp"
)
print(f"Input: {json.dumps(data_with_records, indent=2)}")
print(f"Output: {result3}")

# Test 4: record_path with custom separators
print("\n4. Testing record_path with custom separators:")
result4 = fjn.normalize_one(
    data_with_records,
    record_path="results",
    meta="metadata.version,metadata.timestamp",
    array_prefix="_",
    array_suffix=""
)
print(f"Output: {result4}")

# Test 5: Missing record_path
print("\n5. Testing missing record_path:")
result5 = fjn.normalize_one(
    {"user": {"name": "John"}},
    record_path="nonexistent.path"
)
print(f"Input: {{\"user\": {{\"name\": \"John\"}}}}")
print(f"Output: {result5}")

# Test 6: Missing meta fields
print("\n6. Testing missing meta fields:")
result6 = fjn.normalize_one(
    data_with_records,
    record_path="results",
    meta="metadata.version,metadata.missing_field"
)
print(f"Output: {result6}")

# Test 7: Batch processing with dict inputs
print("\n7. Testing batch processing with dict inputs:")
batch_data = [
    {"user": {"name": "Alice", "tags": ["a", "b"]}},
    {"user": {"name": "Bob", "tags": ["c", "d"]}},
    {"user": {"name": "Charlie", "tags": ["e"]}}
]
result7 = fjn.normalize_many(batch_data)
print(f"Input: {batch_data}")
print(f"Output: {result7}")

# Test 8: Batch with record_path
print("\n8. Testing batch with record_path:")
batch_with_records = [
    {
        "id": 1,
        "items": [{"name": "prod1", "price": 10}, {"name": "prod2", "price": 20}],
        "category": "electronics"
    },
    {
        "id": 2,
        "items": [{"name": "prod3", "price": 15}],
        "category": "books"
    }
]
result8 = fjn.normalize_many(
    batch_with_records,
    record_path="items",
    meta="id,category"
)
print(f"Output: {result8}")

print("\nAll tests completed!")