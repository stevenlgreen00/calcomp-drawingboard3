#!/usr/bin/env python3
"""Find out whether the tablet can tell a pressure pen, a click pen and a puck apart.

Records each tool with pressure reporting on, in the formats that may identify it
(GTCO "DrawingBoard III Commands"):

    17  ASCII; a line starts with * (puck), # (pen) or ! (pressure pen)
    21  7 bytes; byte 1 bit 5 = pen, bits 5+4 = pressure pen
    22  7 bytes; no tool type, but a pressure byte (see pressure_test.py)

Nothing is saved in the tablet. The driver must not be attached:

    sudo systemctl stop calcomp-attach@ttyUSB0
    python3 tools/tool_id_test.py
    sudo systemctl start calcomp-attach@ttyUSB0
"""

import argparse
import collections
import json
import os
import re
import sys
import termios
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capture as c  # noqa: E402
import pressure_test as pt  # noqa: E402

TOOLS = [("pressure_pen", "PRESSURE pen", "press the tip slowly harder"),
         ("click_pen", "CLICK-ONLY pen", "press the tip"),
         ("puck", "PUCK", "press button 0")]
SECONDS = 8


def describe(data, fmt):
    """Count what might identify the tool: {marker: packets}."""
    if fmt == 17:
        lines = [l.strip() for l in re.split(rb"[\r\n]+", data)[1:-1] if l.strip()]
        return collections.Counter(chr(l[0]) for l in lines)
    if fmt == 22:
        return collections.Counter(p for p, _ in pt.frames(data, 22))
    marks, i = collections.Counter(), 0
    while i + 6 < len(data):
        if data[i] & 0x80 and not any(b & 0x80 for b in data[i + 1:i + 7]):
            marks[f"{(data[i] >> 3) & 0x0f:04b}"] += 1      # PR, C/P, bit 4, bit 3
            i += 7
        else:
            i += 1
    return marks


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="/dev/ttyUSB0")
    args = ap.parse_args()
    try:
        fd = c.open_port(args.port, 9600)
    except (OSError, termios.error) as e:
        sys.exit(f"can't open {args.port}: {e}\n(is the driver still attached? "
                 "sudo systemctl stop calcomp-attach@ttyUSB0)")

    log = {}
    try:
        for key, name, press in TOOLS:
            print(f"\n=== {name} ===  Wake it with a button press; keep the other tools away.")
            if input("Press Enter when ready, or s to skip: ").strip().lower() == "s":
                continue
            for fmt in (21, 17, 22):
                pt.setup(fd, fmt)
                input(f"[format {fmt}] Press Enter, HOVER for 4 seconds, then {press} until it stops...")
                termios.tcflush(fd, termios.TCIFLUSH)
                hover = c.read_for(fd, SECONDS / 2)
                print("  now press")
                down = c.read_for(fd, SECONDS / 2)
                log[f"{key}_{fmt}"] = {"hover_hex": hover.hex(" "), "down_hex": down.hex(" ")}
                for part, data in (("hover", hover), ("press", down)):
                    print(f"  {part}: {dict(describe(data, fmt).most_common(8))}")
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        os.close(fd)

    out = os.path.join(c.CAPTURE_DIR, "tool-id-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    with open(out, "w") as f:
        json.dump(log, f)
    print(f"\nsaved {out}")


if __name__ == "__main__":
    main()
