#!/usr/bin/env python3
"""Compare how smoothly packets arrive for several formats and packet rates.

7-byte packets at 125/s nearly fill 9600 baud. Some USB-serial adapters only
pass data on when the line pauses or their 64-byte buffer is full, so they then
deliver about 8 packets at once, every 70 ms.

Lay the puck on the tablet and press a button to wake it; it can stay there for
the whole test. Run it while the driver is NOT attached:

    python3 tools/rate_test.py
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

RUNS = [(23, 125), (21, 125), (21, 100), (21, 75), (21, 110)]


def setup(fd, fmt, rate):
    for cmd in (b"\x11", b"\x1b%VR1\r"):
        c.send(fd, cmd, 0.25)
    time.sleep(1)
    cmds = [b"\x1b%A1\r", b"\x1b%Q\r", b"\x1b%%^%d\r" % fmt, b"\x1b%JR1000,0\r",
            b"\x1b%VA1\r" if fmt == 21 else b"\x1b%VA0\r"]
    if rate != 125:
        cmds.append(b"\x1b%%W%d\r" % rate)
    for cmd in cmds + [b"\x1b%X0\r", b"\x1b%Y0\r", b"\x1b%R\r"]:
        c.send(fd, cmd, 0.25)
    termios.tcflush(fd, termios.TCIFLUSH)


def measure(fd, fmt, rate, seconds):
    setup(fd, fmt, rate)
    reads = []
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if select.select([fd], [], [], 0.05)[0]:
            chunk = os.read(fd, 4096)
            reads.append((time.monotonic(), sum(b >> 7 for b in chunk), len(chunk)))
    return reads


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="/dev/ttyUSB0")
    ap.add_argument("--seconds", type=float, default=6)
    args = ap.parse_args()
    try:
        fd = c.open_port(args.port, 9600)
    except (OSError, termios.error) as e:
        sys.exit(f"can't open {args.port}: {e}\n(is the driver still attached?)")
    input("Lay the puck on the tablet, press one of its buttons to wake it, "
          "leave it there, then press Enter...")
    out = []
    for fmt, rate in RUNS:
        reads = measure(fd, fmt, rate, args.seconds)
        # only reads that finish or start a packet count as deliveries
        times = [t for t, n, _ in reads if n]
        gaps = sorted((b - a) * 1000 for a, b in zip(times, times[1:]))
        out.append({"format": fmt, "asked_pps": rate, "reads": reads})
        if len(gaps) < 5:
            print(f"format {fmt} at {rate:3}/s: no steady data (is the puck awake?)")
            continue
        pps = sum(n for _, n, _ in reads[1:]) / (reads[-1][0] - reads[0][0])
        print(f"format {fmt} at {rate:3}/s: measured {pps:5.1f}/s, gap median "
              f"{gaps[len(gaps) // 2]:3.0f} ms, 95% {gaps[int(len(gaps) * .95)]:3.0f} ms, "
              f"longest {gaps[-1]:3.0f} ms")
    path = os.path.join(c.CAPTURE_DIR, "rates-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    with open(path, "w") as f:
        json.dump(out, f)
    print(f"saved {path}\nTest finished. The driver is starting again.")
    os.close(fd)


if __name__ == "__main__":
    main()
