#!/usr/bin/env python3
"""Locate and rewrite a single integer KV in a GGUF header, in place.

Never used on an Ollama-managed blob: caller must pass a *copy*. The KV block sits
before the tensor-info block, so rewriting an existing u32 changes no offsets.
"""
import struct
import sys

SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}


def skip_val(f, t):
    """Consume one value of GGUF type t, returning (offset, nbytes) for scalar ints."""
    if t in (8,):  # string
        n = struct.unpack("<Q", f.read(8))[0]
        f.seek(n, 1)
        return None
    if t == 9:  # array
        et = struct.unpack("<I", f.read(4))[0]
        n = struct.unpack("<Q", f.read(8))[0]
        for _ in range(n):
            skip_val(f, et)
        return None
    off = f.tell()
    f.seek(SIZES[t], 1)
    return off, SIZES[t]


def walk(path, want_key=None):
    out = []
    with open(path, "rb") as f:
        magic = f.read(4)
        if magic != b"GGUF":
            raise SystemExit("not a GGUF file")
        ver = struct.unpack("<I", f.read(4))[0]
        nt, nkv = struct.unpack("<QQ", f.read(16))
        for _ in range(nkv):
            klen = struct.unpack("<Q", f.read(8))[0]
            key = f.read(klen).decode("utf-8", "replace")
            vt = struct.unpack("<I", f.read(4))[0]
            loc = skip_val(f, vt)
            out.append((key, vt, loc))
            if want_key and key == want_key:
                return key, vt, loc
    return out


def main():
    if len(sys.argv) < 4:
        print("usage: gguf_patch_kv.py <file.gguf> <key> <new_int> [--list]")
        raise SystemExit(2)
    path, key, newval = sys.argv[1], sys.argv[2], int(sys.argv[3])
    hit = walk(path, key)
    if isinstance(hit, list):
        print(f"key {key!r} not found")
        raise SystemExit(1)
    _, vt, loc = hit
    if loc is None or vt not in (2, 3, 4, 5, 10, 11):
        raise SystemExit(f"key {key!r} type {vt} is not a scalar int")
    off, nbytes = loc
    fmt = {2: "<H", 3: "<h", 4: "<I", 5: "<i", 10: "<Q", 11: "<q"}[vt]
    with open(path, "r+b") as f:
        f.seek(off)
        old = struct.unpack(fmt, f.read(nbytes))[0]
        f.seek(off)
        f.write(struct.pack(fmt, newval))
        f.flush()
        f.seek(off)
        back = struct.unpack(fmt, f.read(nbytes))[0]
    print(f"patched {key}: {old} -> {back} at byte offset {off} (type {vt})")
    if back != newval:
        raise SystemExit("verify failed")


if __name__ == "__main__":
    main()
