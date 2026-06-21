#!/usr/bin/env python3

import rustjsonnorm as fjn
import json

def test_meta_prefix():
    """Test meta_prefix parameter"""
    print("Testing meta_prefix...")

    data_with_records = {
        "results": [
            {"id": 1, "name": "Alice", "score": 95},
            {"id": 2, "name": "Bob", "score": 87}
        ],
        "metadata": {"version": "1.0"}
    }

    # Test meta_prefix
    result = fjn.normalize_one(
        data_with_records,
        record_path="results",
        meta="metadata.version",
        meta_prefix="cfg_"
    )
    print(f"Result with meta_prefix: {result}")

    # Verify the meta field has the prefix applied to the full meta key
    assert len(result) == 2
    assert result[0]["id"] == 1
    assert result[0]["name"] == "Alice"
    assert result[0]["score"] == 95
    assert result[0]["cfg_metadata.version"] == "1.0"  # Prefixed meta field
    assert "metadata.version" not in result[0]  # Original field should not be present

    print("✓ meta_prefix test passed")

def test_record_prefix():
    """Test record_prefix parameter"""
    print("Testing record_prefix...")

    data_with_records = {
        "users": [
            {"name": "John", "age": 30},
            {"name": "Jane", "age": 25}
        ],
        "source": "web"
    }

    # Test record_prefix
    result = fjn.normalize_one(
        data_with_records,
        record_path="users",
        record_prefix="usr_"
    )
    print(f"Result with record_prefix: {result}")

    # Verify the record fields have the prefix
    assert len(result) == 2
    assert result[0]["usr_name"] == "John"
    assert result[0]["usr_age"] == 30
    assert result[1]["usr_name"] == "Jane"
    assert result[1]["usr_age"] == 25
    assert "name" not in result[0]  # Original field should not be present
    assert "age" not in result[0]   # Original field should not be present

    print("✓ record_prefix test passed")

def test_both_prefixes():
    """Test both meta_prefix and record_prefix together"""
    print("Testing both prefixes...")

    data_with_records = {
        "users": [
            {"name": "John", "age": 30},
            {"name": "Jane", "age": 25}
        ],
        "source": {"file": "data.json", "type": "test"}
    }

    # Test both prefixes
    result = fjn.normalize_one(
        data_with_records,
        record_path="users",
        meta="source.file,source.type",
        meta_prefix="src_",
        record_prefix="u_"
    )
    print(f"Result with both prefixes: {result}")

    # Verify both prefixes are applied
    assert len(result) == 2
    assert result[0]["u_name"] == "John"
    assert result[0]["u_age"] == 30
    assert result[0]["src_source.file"] == "data.json"
    assert result[0]["src_source.type"] == "test"

    # Verify original fields are not present
    assert "name" not in result[0]
    assert "age" not in result[0]
    assert "source" not in result[0]
    assert "file" not in result[0]
    assert "type" not in result[0]

    print("✓ both prefixes test passed")

def test_empty_prefixes():
    """Test that empty prefixes behave like None (no effect)"""
    print("Testing empty prefixes...")

    data_with_records = {
        "results": [
            {"id": 1, "name": "Alice"}
        ],
        "metadata": {"version": "1.0"}
    }

    # Test with empty strings (should behave as if not provided)
    result1 = fjn.normalize_one(
        data_with_records,
        record_path="results",
        meta="metadata.version",
        meta_prefix="",  # Empty string
        record_prefix=""  # Empty string
    )

    # Test with None (should behave the same)
    result2 = fjn.normalize_one(
        data_with_records,
        record_path="results",
        meta="metadata.version",
        meta_prefix=None,  # None
        record_prefix=None  # None
    )

    print(f"Result with empty prefixes: {result1}")
    print(f"Result with None prefixes: {result2}")

    # Both should produce the same result (no prefixing)
    assert result1 == result2
    assert len(result1) == 1
    assert result1[0]["id"] == 1
    assert result1[0]["name"] == "Alice"
    assert result1[0]["metadata.version"] == "1.0"  # No prefix

    print("✓ empty prefixes test passed")

def test_normalize_many_with_prefixes():
    """Test normalize_many with prefixes"""
    print("Testing normalize_many with prefixes...")

    batch_data = [
        {
            "users": [{"name": "Alice", "score": 95}],
            "metadata": {"batch": "1"}
        },
        {
            "users": [{"name": "Bob", "score": 87}],
            "metadata": {"batch": "1"}
        }
    ]

    # Test normalize_many with prefixes
    result = fjn.normalize_many(
        batch_data,
        record_path="users",
        meta="metadata.batch",
        meta_prefix="batch_",
        record_prefix="u_"
    )
    print(f"Result from normalize_many: {result}")

    assert len(result) == 2
    assert result[0]["u_name"] == "Alice"
    assert result[0]["u_score"] == 95
    assert result[0]["batch_metadata.batch"] == "1"
    assert result[1]["u_name"] == "Bob"
    assert result[1]["u_score"] == 87
    assert result[1]["batch_metadata.batch"] == "1"

    print("✓ normalize_many with prefixes test passed")

def test_no_record_path():
    """Test that prefixes don't affect normal flattening (no record_path)"""
    print("Testing prefixes without record_path...")

    data = {
        "user": {"name": "John", "age": 30},
        "config": {"version": "1.0"}
    }

    # Without record_path, prefixes should have no effect
    result = fjn.normalize_one(
        data,
        meta_prefix="cfg_",
        record_prefix="rec_"
    )
    print(f"Result without record_path: {result}")

    # Should flatten normally without applying prefixes
    assert "user.name" in result
    assert "user.age" in result
    assert "config.version" in result
    assert result["user.name"] == "John"
    assert result["user.age"] == 30
    assert result["config.version"] == "1.0"

    print("✓ no record_path test passed")

if __name__ == "__main__":
    print("Testing prefix functionality...\n")

    test_meta_prefix()
    test_record_prefix()
    test_both_prefixes()
    test_empty_prefixes()
    test_normalize_many_with_prefixes()
    test_no_record_path()

    print("\n✅ All prefix tests passed!")