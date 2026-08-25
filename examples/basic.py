"""Basic one-shot usage of pyheatshrink.

Run: python examples/basic.py
"""
import pyheatshrink

data = b"hello world " * 1000

compressed = pyheatshrink.compress(data)
print("compressed %d -> %d bytes" % (len(data), len(compressed)))

restored = pyheatshrink.decompress(compressed)
assert restored == data, "round-trip mismatch"
print("round-trip OK")

# A bytes-like object is fine too.
restored2 = pyheatshrink.decompress(memoryview(compressed))
assert restored2 == data
print("memoryview input OK")
