# Fastest Run-Length Encoder

[![make.fun · u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58.svg)](https://make.fun/c/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![rank](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/Auuuaa/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58-entry/rank.svg)](https://make.fun/c/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)
[![reward](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/Auuuaa/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58-entry/reward.svg)](https://make.fun/c/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?utm_source=github&utm_medium=readme&utm_campaign=u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58)

A Python 3 program that reads one line of lowercase ASCII letters from
stdin and writes its run-length encoding to stdout. Every run is
emitted as the letter followed by its count, including singletons:

```
aaabbc  ->  a3b2c1
```

## How it is fast

The encoder adapts to the input shape, based on benchmarks over
alternating, random, word-like, short-run, and long-run inputs:

- **Small inputs** use a tight byte loop over `sys.stdin.buffer`
  bytes with precomputed flush tables (`b'a1'` pairs and
  `b'a2'`..`b'a15'` chunks), so the common flush is one table lookup
  plus `bytearray.extend` — no `str()`/`encode()` per run and no
  regex import cost.
- **Large inputs** are processed in 256 KiB blocks whose boundaries
  are moved to run ends. A C regex finds runs of length >= 2; the
  singleton gaps between them are emitted with strided bytearray
  slice assignment at C speed. A per-block sample picks the pattern:
  an `a{2,}|b{2,}|...|z{2,}` alternation when runs cover much of the
  sample (very fast on long runs), otherwise a capped backreference
  pattern (fast on singletons; the cap avoids the backreference
  pattern's superlinear cost on huge runs, and chunks are merged).
  If run density is high — random or short-run text, where match
  objects cost more than they save — the block bails out to the
  byte loop.

Edge cases handled: empty input, missing trailing newline, CRLF,
very long lines, and counts of 10, 100, or far beyond.

## Run

```sh
echo aaabbc | python3 main.py
# a3b2c1
```

No dependencies beyond the Python 3 standard library.

## License

MIT — see [LICENSE](LICENSE).
