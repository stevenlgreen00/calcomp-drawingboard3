#!/usr/bin/env python3
"""Find out whether a pen is pressure sensitive, and which format reports it.

Switches pressure reporting on, then records the tip being pressed slowly
harder in each binary format that can carry pressure (GTCO "DrawingBoard III
Commands"):

    23  6 bytes, pressure 0-31 replaces the button bits
    22  7 bytes, pressure 0-255 plus buttons
    20  10 bytes, pressure 0-127 plus buttons, tilt and height

Nothing is saved in the tablet; re-attaching the driver (or power-cycling the
tablet) restores the normal setup. The driver must not be attached:

    sudo systemctl stop calcomp-attach@ttyUSB0
    python3 tools/pressure_test.py
    sudo systemctl start calcomp-attach@ttyUSB0
"""

import argparse
import json
import os
import sys
import termios
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capture as c  # noqa: E402

MIN_LEVELS = 6      # a click tip gives 2 levels (up, down); more means pressure


def frames(data, fmt):
    """Yield (pressure, buttons) per packet; buttons is None if not reported."""
    tail = {23: 5, 22: 5, 20: 9}[fmt]       # bytes with bit 7 clear after the sync byte
    i = 0
    while i + tail < len(data):
        body = data[i + 1:i + 1 + tail]
        if not data[i] & 0x80 or any(b & 0x80 for b in body):
            i += 1
            continue
        code = (data[i] >> 2) & 0x1f
        if fmt == 23:
            yield code, None
        elif fmt == 22:
            if i > 0:                       # pressure comes just before the sync byte
                yield data[i - 1], code
        else:
            yield body[7], code
        i += 1 + tail


def setup(fd, fmt):
    for cmd in (b"\x11", b"\x1b%VR1\r"):
        c.send(fd, cmd, 0.25)
    time.sleep(1)
    for cmd in (b"\x1b%A1\r", b"\x1b%Q\r", b"\x1b%%^%d\r" % fmt, b"\x1b%JR1000,0\r",
                b"\x1b%VA1\r", b"\x1b%R\r"):
        c.send(fd, cmd, 0.25)
    termios.tcflush(fd, termios.TCIFLUSH)


def record(fd, fmt, text):
    print(f"\n[format {fmt}] {text}")
    input("  Press Enter to start, and Enter again when done (max 20 s)...")
    termios.tcflush(fd, termios.TCIFLUSH)
    data = c.read_for(fd, 20, stop_on_enter=True)
    return data, list(frames(data, fmt))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="/dev/ttyUSB0")
    args = ap.parse_args()
    try:
        fd = c.open_port(args.port, 9600)
    except (OSError, termios.error) as e:
        sys.exit(f"can't open {args.port}: {e}\n(is the driver still attached? "
                 "sudo systemctl stop calcomp-attach@ttyUSB0)")

    log, found, silent = {}, [], []
    try:
        for fmt in (23, 22, 20):
            setup(fd, fmt)
            raw, tip = record(fd, fmt, "Hover the pen, then press the TIP slowly from light to hard, "
                                       "3 times. Don't touch the side buttons.")
            levels = sorted({p for p, _ in tip})
            log[fmt] = {"tip_hex": raw.hex(" "), "levels": levels}
            print(f"  {len(tip)} packets, {len(levels)} pressure levels"
                  + (f" ({levels[0]} to {levels[-1]})" if levels else ""))
            if not tip:
                silent.append(fmt)
                continue
            if len(levels) >= MIN_LEVELS:
                found.append(fmt)
            if fmt != 23:
                raw, side = record(fd, fmt, "Now hover and press the LOWER side button, then the UPPER one.")
                codes = sorted({b for _, b in side})
                log[fmt].update(side_hex=raw.hex(" "), button_codes=codes)
                print(f"  button codes seen: {codes} (lower should be 2, upper 4)")
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        os.close(fd)

    out = os.path.join(c.CAPTURE_DIR, "pressure-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    with open(out, "w") as f:
        json.dump(log, f)
    print("\n" + "=" * 60)
    if found:
        print(f"PRESSURE SENSITIVE: format(s) {', '.join(map(str, found))} report varying pressure.")
    elif log and len(silent) < len(log):
        print("No varying pressure seen: this looks like a click-tip or lite-touch pen.")
    else:
        print("No packets at all: is the pen awake and in range (power light steady)?")
    if silent:
        print(f"No packets in format(s) {', '.join(map(str, silent))}.")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
