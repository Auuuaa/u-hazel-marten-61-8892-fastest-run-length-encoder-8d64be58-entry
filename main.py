#!/usr/bin/env python3
"""Fastest run-length encoder.

Reads one line of lowercase ASCII letters from stdin and writes its
run-length encoding to stdout: aaabbc -> a3b2c1 (singletons get count 1).

Strategy, chosen by benchmarking on alternating / random / word-like /
long-run inputs:
  * Small inputs: a tight byte loop with precomputed flush tables
    (b'a1' pairs and b'a2'..b'a15' chunks), so the common flush is a
    single table lookup + bytearray.extend, with no str()/encode()
    and no regex import cost.
  * Large inputs, in 256 KiB blocks (boundaries moved to run ends):
    a C regex finds runs of length >= 2; the gaps between them are
    pure singletons and are emitted with strided bytearray slice
    assignment (C speed). A sample picks the pattern per block: an
    a{2,}|b{2,}|... alternation when runs cover much of the sample
    (very fast on long runs, slow on singletons), else a capped
    backreference pattern (fast on singletons; the cap avoids the
    backreference pattern's superlinear cost on huge runs, and the
    chunks are merged back together). If run density turns out high
    (random / short-run text, where match objects cost more than
    they save), it bails out to the byte loop for the block.
"""
import sys

# Precomputed decimal counts for the common range; larger counts fall
# back to str().encode() (rare: at most a handful of runs).
_NUM = [str(i).encode() for i in range(100)]
# _PAIR[c] == bytes([c]) + b'1' for every byte value.
_PAIR = [bytes((c, 49)) for c in range(256)]
# _FL[c][k] == bytes([c]) + str(k).encode() for lowercase c, k < 16.
_FL = [None] * 97 + [
    [bytes((c,)) + str(k).encode() for k in range(16)]
    for c in range(97, 123)
]


def _manual(data):
    """Byte-loop encoder; fastest for small and short-run inputs."""
    if not data:
        return b""
    out = bytearray()
    ext = out.extend
    pair = _PAIR
    fl = _FL
    num = _NUM
    prev = data[0]
    cnt = 1
    for c in data[1:]:
        if c == prev:
            cnt += 1
        elif cnt == 1:
            ext(pair[prev])
            prev = c
        elif cnt < 16 and 97 <= prev < 123:
            ext(fl[prev][cnt])
            prev = c
            cnt = 1
        else:
            out.append(prev)
            ext(num[cnt] if cnt < 100 else str(cnt).encode())
            prev = c
            cnt = 1
    if cnt == 1:
        ext(pair[prev])
    elif cnt < 16 and 97 <= prev < 123:
        ext(fl[prev][cnt])
    else:
        out.append(prev)
        ext(num[cnt] if cnt < 100 else str(cnt).encode())
    return bytes(out)


def _block(data, alt_pat, cap_pat):
    """Encode one block with the pattern its sample calls for."""
    sample = data[:2048]
    matched = 0
    for m in cap_pat.finditer(sample):
        matched += m.end() - m.start()
    # The alternation pattern only knows lowercase; anything else in
    # the sample sends the block down the general backreference path.
    if matched * 10 >= len(sample) and not sample.translate(
            None, b"abcdefghijklmnopqrstuvwxyz"):
        pat = alt_pat
    else:
        pat = cap_pat

    parts = []
    append = parts.append
    fl = _FL
    num = _NUM
    last = 0
    matches = 0
    ck_pos = 0
    ck_matches = 0
    # A run split by the backreference cap is held here and merged
    # with its continuation chunk instead of being emitted twice.
    pend_ch = -1
    pend_cnt = 0
    pend_end = -1

    def flush_pend():
        nonlocal pend_cnt
        if pend_cnt:
            if pend_cnt < 16 and 97 <= pend_ch < 123:
                append(fl[pend_ch][pend_cnt])
            else:
                append(bytes((pend_ch,)) + (
                    num[pend_cnt] if pend_cnt < 100
                    else str(pend_cnt).encode()))
            pend_cnt = 0

    for m in pat.finditer(data):
        s = m.start()
        e = m.end()
        ch = data[s]
        cont = pend_cnt and s == pend_end and ch == pend_ch
        matches += 1
        if matches - ck_matches >= 128:
            # Too many runs per byte: match objects cost more than
            # the byte loop. `last` is a run boundary, so the rest
            # of the block can be encoded independently. Never bail
            # mid-run (a continuation chunk), or the pending count
            # and the remainder would emit the run in two pieces.
            if matches - ck_matches > (s - ck_pos) // 50 and not cont:
                flush_pend()
                if last < len(data):
                    append(_manual(data[last:]))
                return b"".join(parts)
            ck_pos = s
            ck_matches = matches
        if cont:
            pend_cnt += e - s
            pend_end = e
            last = e
            continue
        flush_pend()
        if s > last:
            gap = data[last:s]
            seg = bytearray(2 * len(gap))
            seg[0::2] = gap
            seg[1::2] = b"1" * len(gap)
            append(seg)
        pend_ch = ch
        pend_cnt = e - s
        pend_end = e
        last = e
    flush_pend()
    if last < len(data):
        gap = data[last:]
        seg = bytearray(2 * len(gap))
        seg[0::2] = gap
        seg[1::2] = b"1" * len(gap)
        append(seg)
    return b"".join(parts)


def _large(data):
    """Blockwise regex + strided-gap encoder for large inputs."""
    import re

    alt_pat = re.compile(
        rb"a{2,}|b{2,}|c{2,}|d{2,}|e{2,}|f{2,}|g{2,}|h{2,}|i{2,}|"
        rb"j{2,}|k{2,}|l{2,}|m{2,}|n{2,}|o{2,}|p{2,}|q{2,}|r{2,}|"
        rb"s{2,}|t{2,}|u{2,}|v{2,}|w{2,}|x{2,}|y{2,}|z{2,}")
    cap_pat = re.compile(rb"(.)\1{1,255}", re.DOTALL)
    n = len(data)
    parts = []
    start = 0
    while start < n:
        end = min(start + 262144, n)
        if end < n and data[end] == data[end - 1]:
            # Move the boundary to the end of the crossing run so
            # blocks stay independent (lstrip does this at C speed).
            tail = data[end:]
            end += len(tail) - len(tail.lstrip(data[end - 1:end]))
        parts.append(_block(data[start:end], alt_pat, cap_pat))
        start = end
    return b"".join(parts)


def main():
    data = sys.stdin.buffer.read()
    # One line only; tolerate CRLF and a missing trailing newline.
    data = data.partition(b"\n")[0].rstrip(b"\r")
    # Below ~32 KiB the regex import + scan cannot pay for itself.
    out = _large(data) if len(data) >= 32768 else _manual(data)
    sys.stdout.buffer.write(out + b"\n")


if __name__ == "__main__":
    main()
