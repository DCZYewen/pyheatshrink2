"""Round-trip and streaming tests for pyheatshrink.

Runnable with pytest or directly: python tests/test_pyheatshrink.py
"""
import random
import sys
import unittest

import pyheatshrink


def chunked(data, sizes):
    """Split data into pseudo-random chunks."""
    rng = random.Random(1234)
    out = []
    i = 0
    while i < len(data):
        n = rng.choice(sizes)
        out.append(data[i:i + n])
        i += n
    return out


class TestRoundTrip(unittest.TestCase):
    PARAMS = [(8, 4), (4, 3), (11, 4), (15, 6), (5, 3)]

    def check(self, data, window_sz2, lookahead_sz2):
        enc = pyheatshrink.Encoder(window_sz2, lookahead_sz2)
        dec = pyheatshrink.Decoder(window_sz2, lookahead_sz2)
        self.assertEqual(
            dec.decode(enc.encode(data)), data,
            "round-trip failed for w=%d l=%d len=%d"
            % (window_sz2, lookahead_sz2, len(data)),
        )

    def test_empty(self):
        for w, l in self.PARAMS:
            self.check(b"", w, l)

    def test_short_inputs(self):
        for n in range(1, 40):
            for w, l in self.PARAMS:
                self.check(bytes(range(n)) * 3, w, l)

    def test_random_data(self):
        rng = random.Random(42)
        for n in (0, 1, 63, 64, 65, 1000, 10000):
            data = bytes(rng.getrandbits(8) for _ in range(n))
            for w, l in self.PARAMS:
                self.check(data, w, l)

    def test_repetitive_data(self):
        data = b"abcabcabc" * 5000
        for w, l in self.PARAMS:
            self.check(data, w, l)

    def test_one_shot_helpers(self):
        data = b"hello world, hello world, hello world"
        self.assertEqual(
            pyheatshrink.decompress(pyheatshrink.compress(data)), data)
        self.assertEqual(
            pyheatshrink.decompress(
                pyheatshrink.compress(data, window_sz2=11, lookahead_sz2=5),
                window_sz2=11, lookahead_sz2=5),
            data)


class TestStreaming(unittest.TestCase):
    def test_stream_matches_one_shot(self):
        rng = random.Random(7)
        data = bytes(rng.getrandbits(8) for _ in range(50000))
        for w, l in [(8, 4), (11, 4)]:
            enc = pyheatshrink.Encoder(w, l)
            dec = pyheatshrink.Decoder(w, l)
            compressed = enc.encode(data)
            enc.reset()
            self.assertEqual(compressed, b"".join(
                enc.encode_stream(chunked(data, [1, 7, 64, 300]))))
            streamed = b"".join(
                dec.decode_stream(chunked(compressed, [1, 5, 33, 512])))
            self.assertEqual(streamed, data)

    def test_stream_empty_input(self):
        enc = pyheatshrink.Encoder()
        dec = pyheatshrink.Decoder()
        self.assertEqual(b"".join(enc.encode_stream([])), b"")
        self.assertEqual(
            b"".join(dec.decode_stream(enc.encode_stream([]))), b"")

    def test_generators_as_input(self):
        def gen():
            yield b"hello "
            yield b"world"
        enc = pyheatshrink.Encoder()
        dec = pyheatshrink.Decoder()
        self.assertEqual(
            b"".join(dec.decode_stream(enc.encode_stream(gen()))),
            b"hello world")


class TestErrors(unittest.TestCase):
    def test_bad_window(self):
        with self.assertRaises(ValueError):
            pyheatshrink.Encoder(window_sz2=3)
        with self.assertRaises(ValueError):
            pyheatshrink.Encoder(window_sz2=16)

    def test_bad_lookahead(self):
        with self.assertRaises(ValueError):
            pyheatshrink.Encoder(window_sz2=8, lookahead_sz2=2)
        with self.assertRaises(ValueError):
            pyheatshrink.Encoder(window_sz2=8, lookahead_sz2=8)

    def test_bad_input_buffer_size(self):
        with self.assertRaises(ValueError):
            pyheatshrink.Decoder(input_buffer_size=0)

    def test_type_error(self):
        with self.assertRaises(TypeError):
            pyheatshrink.compress("not bytes")


class TestReuse(unittest.TestCase):
    def test_reset_reuses_encoder(self):
        enc = pyheatshrink.Encoder()
        dec = pyheatshrink.Decoder()
        for data in (b"first stream", b"second stream", b"x" * 5000):
            self.assertEqual(dec.decode(enc.encode(data)), data)
            enc.reset()
            dec.reset()


if __name__ == "__main__":
    unittest.main(verbosity=2)
