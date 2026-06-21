#!/usr/bin/env python3

import rustjsonnorm as fjn
import json

print("Debugging dict input...")

# Test simple dict
data = {"a": 1}
print(f"Input type: {type(data)}")
print(f"Input: {data}")

try:
    result = fjn.normalize_one(data)
    print(f"Success: {result}")
except Exception as e:
    print(f"Error: {e}")
    print(f"Error type: {type(e)}")

# Test if it's recognized as a mapping
print(f"isinstance(data, dict): {isinstance(data, dict)}")
print(f"hasattr(data, 'items'): {hasattr(data, 'items')}")

# Try JSON string instead
json_str = '{"a": 1}'
print(f"\nTesting JSON string: {json_str}")
try:
    result2 = fjn.normalize_one(json_str)
    print(f"Success: {result2}")
except Exception as e:
    print(f"Error: {e}")