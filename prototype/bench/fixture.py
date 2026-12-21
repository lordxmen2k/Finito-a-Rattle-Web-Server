#!/usr/bin/env python3
"""Create a deterministic benchmark fixture tree for Finito comparisons.

Usage: python3 fixture.py /work/bench/site
"""
import os
import random
import shutil
import sys

SIZES = {
    "1k.bin": 1024,
    "64k.bin": 64 * 1024,
    "1m.bin": 1024 * 1024,
    "8m.bin": 8 * 1024 * 1024,
}


def fill_bytes(seed, size):
    return random.Random(seed).randbytes(size)


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "/work/bench/site"
    if os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(os.path.join(root, "sub"))
    os.makedirs(os.path.join(root, "empty"))

    for i, (name, size) in enumerate(SIZES.items()):
        with open(os.path.join(root, name), "wb") as f:
            f.write(fill_bytes(1000 + i, size))

    with open(os.path.join(root, "hello.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("hello finito benchmark\n" * 64)

    with open(os.path.join(root, "sub", "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write("<!doctype html><title>sub</title><h1>sub index</h1>\n")

    os.symlink("1k.bin", os.path.join(root, "link-inside.bin"))
    os.symlink("/etc/hostname", os.path.join(root, "link-outside.bin"))

    for name, size in SIZES.items():
        path = os.path.join(root, name)
        assert os.path.getsize(path) == size, path
        print(f"created {path} ({size} bytes)")


if __name__ == "__main__":
    main()
