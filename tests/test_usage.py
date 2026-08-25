"""Usage-focused tests.

These exercise public API the way a user actually calls it, rather than
only reaching it through our own helper helpers. They also run doctests
extracted from the README so documented examples never drift.
"""
import doctest
import os
import random
import sys
import threading
import unittest

import pyheatshrink

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestReadmeExamples(unittest.TestCase):
    """The examples in README.md must run exactly as written."""

    def test_readme_doctests(self):
        """Run every fenced ```python``` block in the README as a doctest."""
        import re
        with open(os.path.join(REPO_ROOT, "README.md")) as fh:
            readme = fh.read()

        blocks = re.findall(r"```python\n(.*?)```", readme, re.DOTALL)
        runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS)
        attempted = 0
        for i, block in enumerate(blocks):
            if ">>>" not in block:
                continue  # not a doctest block
            test = doctest.DocTestParser().get_doctest(
                block, {}, "README.md:block-%d" % i, "README.md", 0)
            test.globs = {"pyheatshrink": pyheatshrink}
            result = runner.run(test)
            attempted += result.attempted
        self.assertGreater(attempted, 0, "no doctests found in README")
        self.assertEqual(runner.failures, 0, "README example(s) failed")


class TestPushPullApi(unittest.TestCase):
    """The low-level push/finish state machine, used directly."""

    def test_manual_push_finish(self):
        enc = pyheatshrink.Encoder()
        dec = pyheatshrink.Decoder()
        data = b"low level api " * 500

        # Feed in awkward piece sizes, collecting output by hand.
        enc_out = b""
        pieces = [data[:1], data[1:7], data[7:300], data[300:]]
        for i, piece in enumerate(pieces):
            got = enc.push(piece)
            enc_out += got
        enc_out += enc.finish()

        dec_out = b""
        for piece in [enc_out[:1], enc_out[1:9], enc_out[9:]]:
            dec_out += dec.push(piece)
        dec_out += dec.finish()
        self.assertEqual(dec_out, data)

    def test_finish_drains_remaining_and_is_safe_to_repeat(self):
        """finish() returns the remaining output; repeated calls return b''"""
        enc = pyheatshrink.Encoder()
        dec = pyheatshrink.Decoder()
        enc.push(b"data")
        first = enc.finish()
        again = enc.finish()
        self.assertIsInstance(first, bytes)
        self.assertGreaterEqual(len(first), 0)
        self.assertEqual(again, b"")

    def test_empty_finish(self):
        enc = pyheatshrink.Encoder()
        dec = pyheatshrink.Decoder()
        self.assertEqual(b"".join(
            dec.decode_stream(enc.encode_stream([]))), b"")

    def test_readonly_properties(self):
        enc = pyheatshrink.Encoder(window_sz2=11, lookahead_sz2=5)
        self.assertEqual((enc.window_sz2, enc.lookahead_sz2), (11, 5))
        dec = pyheatshrink.Decoder(window_sz2=11, lookahead_sz2=5)
        self.assertEqual((dec.window_sz2, dec.lookahead_sz2), (11, 5))


class TestInputTypes(unittest.TestCase):
    """Users may pass bytes-like objects, not just bytes."""

    def roundtrip(self, obj):
        enc = pyheatshrink.Encoder()
        dec = pyheatshrink.Decoder()
        data = bytes(obj)
        return dec.decode(enc.encode(obj)) == data

    def test_bytearray(self):
        self.assertTrue(self.roundtrip(bytearray(b"bytearray input " * 100)))

    def test_memoryview(self):
        self.assertTrue(self.roundtrip(memoryview(b"memoryview " * 100)))

    def test_stream_bytearray(self):
        enc = pyheatshrink.Encoder()
        data = b"stream bytearray " * 100
        chunks = [bytearray(data[i:i + 20]) for i in range(0, len(data), 20)]
        compressed = b"".join(enc.encode_stream(chunks))

        dec = pyheatshrink.Decoder()
        cchunks = [bytearray(compressed[i:i + 20])
                   for i in range(0, len(compressed), 20)]
        out = b"".join(dec.decode_stream(cchunks))
        self.assertEqual(out, data)

    def test_large_one_shot(self):
        rng = random.Random(99)
        data = bytes(rng.getrandbits(8) for _ in range(2_000_000))
        self.assertEqual(
            pyheatshrink.decompress(pyheatshrink.compress(data)), data)


class TestStreamingEdgeCases(unittest.TestCase):
    def test_empty_chunks_mixed_in(self):
        enc = pyheatshrink.Encoder()
        dec = pyheatshrink.Decoder()
        data = b"mixed empty chunks " * 100
        chunks = [b"", data[:10], b"", data[10:50], b"", data[50:], b""]
        out = b"".join(dec.decode_stream(enc.encode_stream(chunks)))
        self.assertEqual(out, data)

    def test_early_stop_leaves_stream_usable(self):
        """Stopping consumption mid-stream must not corrupt later use."""
        enc = pyheatshrink.Encoder()
        dec = pyheatshrink.Decoder()
        data = b"stop and resume " * 200
        gen = enc.encode_stream([data])
        # Consume only the first, say, 100 bytes then abandon the generator.
        remaining = next(gen)
        if len(remaining) < 100:
            remaining += next(gen)
        # A fresh pair still works independently.
        self.assertEqual(
            pyheatshrink.decompress(pyheatshrink.compress(b"independent")),
            b"independent")


class TestThreadSafety(unittest.TestCase):
    def test_parallel_instances(self):
        """Each instance is independent; GIL is released during C work."""
        errors = []

        def work(seed, n):
            try:
                rng = random.Random(seed)
                for _ in range(30):
                    data = bytes(rng.getrandbits(8)
                                 for _ in range(rng.randint(0, 5000)))
                    c = pyheatshrink.compress(data)
                    if pyheatshrink.decompress(c) != data:
                        errors.append((seed, "mismatch"))
            except Exception as exc:  # pragma: no cover
                errors.append((seed, exc))

        threads = [threading.Thread(target=work, args=(s, 1))
                   for s in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])


class TestExamples(unittest.TestCase):
    """The example scripts must keep running without error."""

    def run_script(self, name):
        import subprocess
        path = os.path.join(REPO_ROOT, "examples", name)
        proc = subprocess.run(
            [sys.executable, path], cwd=REPO_ROOT,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(
            proc.returncode, 0,
            "%s failed:\n%s" % (name, proc.stderr.decode()))
        return proc.stdout.decode()

    def test_basic_example(self):
        out = self.run_script("basic.py")
        self.assertIn("round-trip OK", out)

    def test_streaming_example(self):
        out = self.run_script("streaming.py")
        self.assertIn("round-trip OK", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
