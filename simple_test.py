#!/usr/bin/env python3

import rustjsonnorm as fjn
import json

print("Testing simple dict input...")
data = {"user": {"name": "John", "age": 30, "tags": ["developer", "python"]}}
print(f"Input: {data}")
result = fjn.normalize_one(data)
print(f"Output: {result}")

print("\nTesting record_path...")
data_with_records = {
    "results": [
        {"id": 1, "name": "Alice", "scores": [85, 92]},
        {"id": 2, "name": "Bob", "scores": [78, 88]}
    ],
    "metadata": {"version": "1.0", "timestamp": "2023-01-01"}
}
result = fjn.normalize_one(
    data_with_records,
    record_path="results",
    meta="metadata.version,metadata.timestamp"
)
print(f"Output: {result}")

print("\nTesting batch...")
batch_data = [
    {"user": {"name": "Alice", "tags": ["a", "b"]}},
    {"user": {"name": "Bob", "tags": ["c", "d"]}}
]
result = fjn.normalize_many(batch_data)
print(f"Output: {result}")

print("\nAll tests passed!")