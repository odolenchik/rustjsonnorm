#!/usr/bin/env python3

# Let's add some debug prints to the Rust code by temporarily modifying it
# But first, let's see if we can understand what's happening

import rustjsonnorm as fjn

# Let's check what methods are available on the module
print("Module attributes:")
attrs = [attr for attr in dir(fjn) if not attr.startswith('_')]
print(attrs)

# Let's also check if we can call the function with positional args
try:
    result = fjn.normalize_one('{"test": "value"}')
    print(f"String input works: {result}")
except Exception as e:
    print(f"String input failed: {e}")

# Let's see if we can inspect the function signature
import inspect
try:
    sig = inspect.signature(fjn.normalize_one)
    print(f"Function signature: {sig}")
except Exception as e:
    print(f"Could not get signature: {e}")