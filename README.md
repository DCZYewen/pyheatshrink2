# pyheatshrink

Streaming [heatshrink](https://github.com/DCZYewen/heatshrink) compression
for Python, exposed through [pybind11](https://github.com/pybind/pybind11).

Heatshrink's C API is inherently streaming (`sink` / `poll` / `finish`), so
this binding mirrors it directly. Wrapping the C state machine means memory
usage stays **bounded regardless of input size** — you never have to buffer a
whole file in memory.

## Features

- **Streaming**: feed data in arbitrary-sized chunks with `encode_stream` /
  `decode_stream`; consume output incrementally as it is produced.
- **One-shot helpers**: `compress` / `decompress` for convenience.
- **Independent instances**: each `Encoder` / `Decoder` owns its own C struct
  (RAII) — safe to use multiple in parallel, including from different threads
  (the C work runs with the GIL released).
- **Well-encapsulated**: no global state, automatic cleanup, validation and
  clear errors on misuse.

## License

- The `pyheatshrink` binding code is licensed under the **MIT License**
  (see [`LICENSE`](LICENSE)).
- The bundled `heatshrink/` C library is by Scott Vokes and is licensed
  under the **ISC License** (see [`heatshrink/LICENSE`](heatshrink/LICENSE)).

## Install / build

The module is built in-place from the bundled `heatshrink/` submodule.

```bash
pip install "pybind11>=2.11"
python setup.py build_ext --inplace
```

Or install as a regular package:

```bash
pip install .
```

> **Supported Python versions:** 3.8 through 3.12. A build against 3.12
> requires pybind11 2.11+ (earlier pybind11 releases do not build on 3.12),
> which is why the floor here is `>=2.11`.

## Quick start

```python
>>> import pyheatshrink
>>> data = b"hello world " * 1000
>>> compressed = pyheatshrink.compress(data)
>>> len(compressed) < len(data)
True
>>> pyheatshrink.decompress(compressed) == data
True
```

### One-shot

```python
>>> data = b"hello world " * 1000
>>> compressed = pyheatshrink.compress(data)
>>> pyheatshrink.decompress(compressed) == data
True
```

### Streaming

```python
>>> import pyheatshrink
>>> data = b"streaming press " * 200
>>> chunks = [data[i:i + 64] for i in range(0, len(data), 64)]
>>> enc = pyheatshrink.Encoder()
>>> compressed = b"".join(enc.encode_stream(chunks))
>>> dec = pyheatshrink.Decoder()
>>> b"".join(dec.decode_stream([compressed]) ) == data
True
```

For real per-line file streaming, see `examples/streaming.py`.

### Lower-level push/pull

The C-like state machine is exposed directly for environments where a
generator doesn't fit:

```python
>>> import pyheatshrink
>>> enc = pyheatshrink.Encoder()
>>> enc.push(b"some data")
b''
>>> out = enc.finish()                 # drain remaining output when done
>>> dec = pyheatshrink.Decoder()
>>> content = b""
>>> for i in range(0, len(out), 7):    # feed back in awkward pieces
...     content += dec.push(out[i:i+7])
>>> content + dec.finish() == b"some data"
True
```

`push` accepts any bytes-like object (`bytes`, `bytearray`, `memoryview`).
`reset()` returns an instance to its initial state for reuse.

## Parameters

Both `Encoder` and `Decoder` take:

| Argument           | Default | Range      | Meaning                        |
|--------------------|---------|------------|--------------------------------|
| `window_sz2`       | `8`     | 4 – 15     | window = 2^window_sz2 bytes    |
| `lookahead_sz2`    | `4`     | 3 .. window-1 | lookahead = 2^lookahead_sz2 |

`Decoder` additionally takes `input_buffer_size` (default `256`, 1 – 65535).

**The `window_sz2` / `lookahead_sz2` used to decode must match those used to
encode.** Invalid combinations raise `ValueError`.

## Errors

Misuse (e.g. `push` after `finish`, invalid parameters, alloc failure) raises
`ValueError` or `RuntimeError` with a descriptive message and the underlying
heatshrink error code.

## Notes

- The bundled `heatshrink/` fork carries a fix for an upstream heap-buffer bug
  that made `window_sz2=15` hang the encoder (`int16_t` search index could not
  represent positions ≥ 32768 and overflowed). The index type was widened to
  `int32_t`. The upstream test suite (12282 tests) passes with this change.
- Output is fully interoperable with the reference heatshrink CLI and library;
  verified in both directions.

## 32-bit targets (ARMv7-A / x86 32-bit / Cortex-M0+)

The C core is validated against 32-bit builds and is safe on low-RAM
embedded targets:

- **No 64-bit types** anywhere in the core (`uint64`/`long long` are unused);
  only `uint8_t`/`uint16_t`/`int32_t`/`size_t`. The state-machine counters are
  `uint16_t` by design and never overflow (the buffer never exceeds
  `2^15 + buffer`, so the values that matter fit in 16 bits), keeping SRAM
  footprint small on Cortex-M0+ (a few KB class device).
- The full upstream test suite passes under a true 32-bit build
  (`gcc -m32`: 12282 dynamic + 1600 static assertions, 0 failures),
  including the `window_sz2=15` case.
- The one place a wider type matters — the encoder search index — is already
  `int32_t` for correctness at all window sizes.

## Tests

```bash
PYTHONPATH=. python tests/test_pyheatshrink.py   # core round-trips & edge cases
PYTHONPATH=. python tests/test_usage.py          # usage, README doctests, examples, threads
# or, everything:
PYTHONPATH=. pytest tests/
```

Coverage includes:

- **Core** (`test_pyheatshrink.py`): round-trips across all window/lookahead
  combinations, random and repetitive data, empty input, streaming vs.
  one-shot equivalence, parameter validation, instance reuse, truncated
  streams, and CLI interop.
- **Usage** (`test_usage.py`): every README example runs as a doctest, the
  `examples/*.py` scripts are executed end-to-end, the low-level `push` /
  `finish` API, `bytes`-like input (`bytearray`, `memoryview`), streaming
  edge cases, and parallel encodes across threads (GIL release).
