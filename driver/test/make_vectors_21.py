#!/usr/bin/env python3
"""Test vectors for calcomp_decode_packet_21() from tools/tool_id_test.py's recording.

The tool comes from what the user was asked to hold, and the rest from decoding
the packet as a bit string, independently of calcomp_proto.h.

Output, one packet per line:
    <14 hex digits> <tool> <pen buttons> <puck button> <pressure> <x> <y> <step>
tool: 1 pen, 2 puck, 3 pressure pen
"""

import json
import re
import sys

TOOLS = {"click_pen_21": 1, "puck_21": 2, "pressure_pen_21": 3}


def main():
    log = json.load(open(sys.argv[1]))
    n = 0
    for name, tool in TOOLS.items():
        for part in ("hover_hex", "down_hex"):
            raw = bytes.fromhex(log[name][part])
            for m in re.finditer(rb"[\x80-\xff][\x00-\x7f]{6}", raw):
                b = "".join(f"{v:08b}" for v in m[0])
                x = int(b[5:8] + b[9:16] + b[17:24], 2)
                y = int(b[29:32] + b[33:40] + b[41:48], 2)
                pen, puck, pressure = 0, -1, 0
                if tool == 3:
                    pressure = int(b[50:56], 2) + (32 if b[49] == "0" else -32)
                    pen = int(pressure > 0)
                elif b[50] == "1":
                    code = int(b[51:56], 2)
                    pen, puck = (code, -1) if tool == 1 else (0, code - 1)
                if part == "hover_hex" and (pen or puck >= 0):
                    sys.exit(f"{name}: button packet while hovering: {m[0].hex()}")
                print(m[0].hex(), tool, pen, puck, pressure, x, y, f"{name}/{part[:-4]}")
                n += 1
    print(f"# {n} packets", file=sys.stderr)


if __name__ == "__main__":
    main()
