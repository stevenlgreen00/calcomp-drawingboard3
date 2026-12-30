#!/usr/bin/env python3
"""Find out why strokes break up: look for pauses in the raw data while writing.

Write quickly on the tablet, first with the pressure pen, then with the click
pen. Pauses with one pen only point to that pen (battery, signal); with both, to
the tablet or the adapter. Cut-off packets mean that bytes were lost on the way
to the computer. Run it while the driver is NOT attached:

    python3 tools/stroke_test.py
    python3 tools/stroke_test.py --loops

A pen lifted quickly goes out of range too, and the tablet then repeats the
pressure pen's last pressure when it comes back, so a lift looks like a pause
within a stroke. With --loops you draw without lifting: every pause is a real one.
"""

import argparse
import json
import os
import select
import sys
import termios
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capture as c  # noqa: E402
from rate_test import setup  # noqa: E402

TOOLS = [("pressure pen", 3), ("click pen", 2)]     # B1 bits 5-4 in format 21


def packets(reads):
    """[(time, tool, tip down, x, y)], number of cut-off packets."""
    out, cur, cut = [], None, 0
    for t, data in reads:
        for b in data:
            if b & 0x80:
                cut += cur is not None
                cur = [b]
            elif cur is not None:
                cur.append(b)
                if len(cur) == 7:
                    tool, v = cur[0] >> 4 & 3, cur[6]
                    down = (v - 128 if v & 64 else v) > -31 if tool == 3 else bool(v & 0x20)
                    out.append((t, tool, down, (cur[0] & 7) << 14 | cur[1] << 7 | cur[2],
                                (cur[3] & 7) << 14 | cur[4] << 7 | cur[5]))
                    cur = None
    return out, cut


def report(name, want, reads):
    pk, cut = packets(reads)
    pairs = list(zip(pk, pk[1:]))
    # tip down on both sides: a pause within a stroke, or a lift hidden by the pause
    pauses = [(b[0] - a[0]) * 1000 for a, b in pairs if a[2] and b[2] and b[0] - a[0] > .035]
    hover = [1 for a, b in pairs if not (a[2] and b[2]) and b[0] - a[0] > .035]
    other = sum(p[1] != want for p in pk)
    print(f"{name}: {len(pk)} packets, {sum(p[2] for p in pk)} with the tip down, "
          f"{cut} cut off, {other} from another tool")
    print(f"  pauses while writing: {len(pauses)} over 35 ms, "
          f"{sum(p > 80 for p in pauses)} over 80 ms, {sum(p > 150 for p in pauses)} over 150 ms, "
          f"longest {max(pauses, default=0):.0f} ms; {len(hover)} others while hovering or lifting")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="/dev/ttyUSB0")
    ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--loops", action="store_true", help="draw loops without lifting the pen")
    ap.add_argument("--pen", choices=["pressure", "click"], help="test only this pen")
    args = ap.parse_args()
    what = "write quickly"
    if args.loops:
        what = "draw fast loops WITHOUT LIFTING the pen"
    try:
        fd = c.open_port(args.port, 9600)
    except (OSError, termios.error) as e:
        sys.exit(f"can't open {args.port}: {e}\n(is the driver still attached?)")
    print("Setting up the tablet...")
    setup(fd, 21, 100)
    log = {}
    for name, want in [t for t in TOOLS if not args.pen or t[0].startswith(args.pen)]:
        input(f"\nTake the {name}. Press Enter, then {what} for {args.seconds:g} s "
              "in the drawing area...")
        termios.tcflush(fd, termios.TCIFLUSH)
        reads, end = [], time.monotonic() + args.seconds
        while time.monotonic() < end:
            if select.select([fd], [], [], 0.05)[0]:
                reads.append((time.monotonic(), os.read(fd, 4096)))
        report(name, want, reads)
        log[name] = [(t, d.hex()) for t, d in reads]
    os.close(fd)
    path = os.path.join(c.CAPTURE_DIR, "strokes-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    with open(path, "w") as f:
        json.dump(log, f)
    print(f"\nsaved {path}\nTest finished. The driver is starting again.")


if __name__ == "__main__":
    main()
