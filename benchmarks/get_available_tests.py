#!/usr/bin/env python3
"""Get list of available test functions in test_benchmarks.py"""

import pytest
import sys

def get_available_tests():
    """Get list of available test function names."""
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

if __name__ == "__main__":
    available_tests = get_available_tests()
    for test in sorted(available_tests):
        print(test)
