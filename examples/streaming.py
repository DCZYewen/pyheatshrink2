"""Streaming usage of pyheatshrink on real byte streams.

Demonstrates chunk-by-chunk encode/decode with bounded memory, mirroring
how you would process a large file or network buffer without buffering it
all at once.

Run: python examples/streaming.py
"""
import os
import tempfile

import pyheatshrink

INPUT_PATH = os.path.join(tempfile.gettempdir(), "pyheat_input.bin")
COMPRESSED_PATH = os.path.join(tempfile.gettempdir(), "pyheat_input.hs")
OUTPUT_PATH = os.path.join(tempfile.gettempdir(), "pyheat_output.bin")

WINDOW_SZ2 = 11
LOOKAHEAD_SZ2 = 4


def write_input():
    # ~1 MB of repetitive + random data written in 1 KB chunks.
    block = (b"the quick brown fox\n" * 40) + b"\x00" * 200
    with open(INPUT_PATH, "wb") as fh:
        for i in range(512):
            fh.write(block)


def main():
    write_input()

    # Stream-encode: read the file line by line, write compressed output.
    encoder = pyheatshrink.Encoder(window_sz2=WINDOW_SZ2,
                                   lookahead_sz2=LOOKAHEAD_SZ2)
    with open(INPUT_PATH, "rb") as src, open(COMPRESSED_PATH, "wb") as dst:
        for chunk in encoder.encode_stream(iter(lambda: src.read(4096), b"")):
            dst.write(chunk)

    # Stream-decode in another process-style step.
    decoder = pyheatshrink.Decoder(window_sz2=WINDOW_SZ2,
                                   lookahead_sz2=LOOKAHEAD_SZ2)
    with open(COMPRESSED_PATH, "rb") as src, open(OUTPUT_PATH, "wb") as dst:
        for chunk in decoder.decode_stream(
                iter(lambda: src.read(2048), b"")):
            dst.write(chunk)

    import hashlib
    def sha(path):
        h = hashlib.sha1()
        with open(path, "rb") as fh:
            for b in iter(lambda: fh.read(65536), b""):
                h.update(b)
        return h.hexdigest()

    orig = os.path.getsize(INPUT_PATH)
    comp = os.path.getsize(COMPRESSED_PATH)
    assert sha(INPUT_PATH) == sha(OUTPUT_PATH), "round-trip mismatch"
    print("streamed %d -> %d bytes (%.1f%%), round-trip OK"
          % (orig, comp, 100.0 * comp / orig))


if __name__ == "__main__":
    main()
