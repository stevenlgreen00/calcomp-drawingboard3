#!/usr/bin/env python3
"""Does the output format change how often a pen loses its signal?

Draw fast loops with the click pen, without lifting, for the whole test (about 50
seconds). It switches between the old setting (format 23, 125/s) and the new one
(format 21, 100/s) in the order old, new, new, old, so that getting tired or
slowing down affects both alike. Run it while the driver is NOT attached:

    python3 tools/format_loss_test.py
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

RUNS = [(23, 125), (21, 100), (21, 100), (23, 125)]


def packets(reads, fmt):
    """[(time, tip down, x, y)]"""
    size, out, cur = (6 if fmt == 23 else 7), [], []
    for t, data in reads:
        for b in data:
            if b & 0x80:
                cur = [b]
            elif cur:
                cur.append(b)
            if len(cur) == size:
                if fmt == 23:
                    code = cur[0] >> 2 & 0x1f
                    tip, x = code < 16 and bool(code & 1), (cur[0] & 3) << 14
                else:
                    tip, x = cur[6] & 0x21 == 0x21, (cur[0] & 7) << 14
                out.append((t, tip, x | cur[1] << 7 | cur[2],
                            (cur[3] & 7) << 14 | cur[4] << 7 | cur[5]))
                cur = []
    return out


def summary(fmt, reads):
    """(pauses over 80 ms, seconds lost in them, % of packets with the tip down, mm/s, seconds)"""
    pk = packets(reads, fmt)
    if len(pk) < 20:
        return None
    gaps = [b[0] - a[0] for a, b in zip(pk, pk[1:])]
    dist = sum(((a[2] - b[2]) ** 2 + (a[3] - b[3]) ** 2) ** .5 for a, b in zip(pk, pk[1:])) / 39.37
    span = pk[-1][0] - pk[0][0]
    return (sum(g > .08 for g in gaps), sum(g for g in gaps if g > .08),
            100 * sum(p[1] for p in pk) / len(pk), dist / span, span)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="/dev/ttyUSB0")
    ap.add_argument("--seconds", type=float, default=8, help="per run (default 8)")
    args = ap.parse_args()
    try:
        fd = c.open_port(args.port, 9600)
    except (OSError, termios.error) as e:
        sys.exit(f"can't open {args.port}: {e}\n(is the driver still attached?)")
    input("Take the CLICK PEN. Press Enter, then draw fast loops WITHOUT LIFTING "
          "until this says stop (about 50 s)...")
    log = []
    for n, (fmt, rate) in enumerate(RUNS, 1):
        print(f"run {n} of {len(RUNS)}, keep drawing...")
        setup(fd, fmt, rate)
        reads, end = [], time.monotonic() + args.seconds
        while time.monotonic() < end:
            if select.select([fd], [], [], 0.05)[0]:
                reads.append((time.monotonic(), os.read(fd, 4096)))
        log.append((fmt, reads))
    os.close(fd)
    print("\nSTOP. Results:")
    for fmt, reads in log:
        r = summary(fmt, reads)
        print(f"  format {fmt}: " + ("no steady data" if r is None else
              f"{r[0]:3} pauses over 80 ms, {r[1]:4.1f} of {r[4]:.1f} s lost, "
              f"tip down {r[2]:3.0f}%, {r[3]:4.0f} mm/s"))
    path = os.path.join(c.CAPTURE_DIR, "format-loss-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    with open(path, "w") as f:
        json.dump([(fmt, [(t, d.hex()) for t, d in reads]) for fmt, reads in log], f)
    print(f"saved {path}\nTest finished. The driver is starting again.")


if __name__ == "__main__":
    main()
