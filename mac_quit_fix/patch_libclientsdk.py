#!/usr/bin/env python3
"""
Patch Warcraft III 1.31.1.12173 PTR (macOS x86_64) Quit infinite-loop hang.

Root cause:
  In Contents/Frameworks/libClientSdk.dylib at offset 0x2c3af0..0x2c3b0e:
    while (uv_loop_close(loop) != 0) {
        uv_run(loop, UV_RUN_NOWAIT);
        ...
    }
  On modern macOS / Rosetta 2 (with dead 2019 PTR endpoints), uv_loop_close()
  always returns UV_EBUSY (-16), causing `jne 0x2c3af0` (75 e0) to spin at
  100% CPU forever when clicking Quit.

Fix (1 byte at file offset 0x2c3b0f):
  75 e0 (jne 0x2c3af0) -> 75 42 (jne 0x2c3b52, function epilogue)
"""
import subprocess
import sys
from pathlib import Path

DEFAULT_DYLIB = Path("/Applications/Warcraft III/x86_64/Warcraft III.app/Contents/Frameworks/libClientSdk.dylib")
OFFSET = 0x2C3B0E
ORIG_BYTES = bytes([0x75, 0xE0])
PATCH_BYTES = bytes([0x75, 0x42])


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DYLIB
    data = bytearray(target.read_bytes())
    cur = bytes(data[OFFSET : OFFSET + 2])

    if cur == PATCH_BYTES:
        print(f"Already patched: {target}")
        return 0
    if cur != ORIG_BYTES:
        print(f"Error: unexpected bytes at {OFFSET:#x}: {cur.hex(' ')}", file=sys.stderr)
        return 1

    data[OFFSET : OFFSET + 2] = PATCH_BYTES
    target.write_bytes(data)
    subprocess.run(["codesign", "-f", "-s", "-", str(target)], check=True)
    print(f"Successfully patched and ad-hoc signed: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
