"""pyheatshrink: streaming heatshrink compression for Python.

Thin, well-encapsulated wrapper around the heatshrink C library with
support for both one-shot and chunk-by-chunk streaming operation.
"""

from ._core import Decoder as _Decoder
from ._core import Encoder as _Encoder

__version__ = "0.1.0"
__all__ = ["Encoder", "Decoder", "compress", "decompress"]


def _as_bytes(data):
    if isinstance(data, bytes):
        return data
    try:
        return bytes(data)
    except TypeError:
        raise TypeError(
            "a bytes-like object is required, not "
            + type(data).__name__
        ) from None


class Encoder(_Encoder):
    """Streaming encoder. Feed data with ``push`` then call ``finish``."""

    def push(self, data):
        """Sink a bytes-like chunk, returning whatever output is ready."""
        return self._push(_as_bytes(data))

    def finish(self):
        """Signal end of input and return the remaining output.

        Safe to call more than once; later calls return ``b""``.
        """
        return self._finish()

    def encode(self, data):
        """Compress ``data`` (bytes-like) in one shot."""
        return self.push(data) + self.finish()

    def encode_stream(self, chunks):
        """Compress an iterable of bytes-like chunks, yielding output chunks.

        Memory usage stays bounded regardless of total input size.
        """
        for chunk in chunks:
            out = self.push(chunk)
            if out:
                yield out
        out = self.finish()
        if out:
            yield out


class Decoder(_Decoder):
    """Streaming decoder. Feed data with ``push`` then call ``finish``.

    ``window_sz2`` and ``lookahead_sz2`` must match the values used to
    encode the data.
    """

    def push(self, data):
        """Sink a bytes-like chunk, returning whatever output is ready."""
        return self._push(_as_bytes(data))

    def finish(self):
        """Signal end of input and return the remaining output.

        Safe to call more than once; later calls return ``b""``.
        """
        return self._finish()

    def decode(self, data):
        """Decompress ``data`` (bytes-like) in one shot."""
        return self.push(data) + self.finish()

    def decode_stream(self, chunks):
        """Decompress an iterable of bytes-like chunks, yielding output chunks.

        Memory usage stays bounded regardless of total input size.
        """
        for chunk in chunks:
            out = self.push(chunk)
            if out:
                yield out
        out = self.finish()
        if out:
            yield out


def compress(data, window_sz2=8, lookahead_sz2=4):
    """One-shot compression of ``data``."""
    return Encoder(window_sz2, lookahead_sz2).encode(data)


def decompress(data, window_sz2=8, lookahead_sz2=4):
    """One-shot decompression of ``data``."""
    return Decoder(window_sz2, lookahead_sz2).decode(data)
