# CalComp DrawingBoard III Linux driver

A kernel input driver for the CalComp (GTCO) DrawingBoard III serial
digitizer. It works with a USB-to-serial adapter. By default the tablet appears
as an **absolute-position mouse**: the pen and the 16-button puck move the
pointer directly to where they are on the tablet, with real left, middle and
right buttons. A **pressure-sensitive pen** is recognised by itself and appears as a
separate pen tablet with pressure. With `tablet_mode=1` the pen and puck appear as
a pen tablet instead, without pressure.

It's a **serio driver**, the same design mainline uses for serial tablets such
as `wacom_serial4`. A small helper (`tools/calcomp_attach.py`) hands the serial
port to the kernel. This is what `inputattach` does, but `inputattach` has no
CalComp type. The driver then binds, sets up the tablet and creates the input
device.

Tested on a model 34180 (18"×12", firmware `70171A 07/14/94 16906-4`).

## Requirements

- The tablet in its **Default setup** (binary format 23, 9600 8N1, Run mode).
  Power-cycling restores it, as long as no Save key on the menu strip was
  pressed.
- Kernel headers and build tools, plus `evtest` for testing:
  ```bash
  sudo apt install linux-headers-$(uname -r) build-essential evtest
  ```
- `serport` (the serial line discipline), a standard module:
  `sudo modprobe serport`.

## Build

```bash
cd driver
make            # builds calcomp_drv.ko for the running kernel
make test       # optional: checks the packet decoder against real captures
```

## Load and attach

```bash
sudo modprobe serport
sudo insmod calcomp_drv.ko
sudo python3 ../tools/calcomp_attach.py /dev/ttyUSB0
```

The attach helper stays in the foreground while the tablet is in use. On
attach, the driver sends the setup commands, which takes about 6 s, and logs
what it found, something like:

```bash
sudo dmesg | grep -i calcomp
```
```
calcomp_drv serio1: firmware: 70171A 07/14/94 16906-4
calcomp_drv serio1: product: CalComp 3400
calcomp_drv serio1: CalComp DrawingBoard III, 18000x12000 counts, on ttyUSB0/serio0
```

For a stable port name, use
`/dev/serial/by-id/usb-Prolific_Technology_Inc._USB-Serial_Controller_D-if00-port0`
instead of `/dev/ttyUSB0`.

## Verify

```bash
grep -A6 "CalComp DrawingBoard" /proc/bus/input/devices
```

This shows the device with `Bus=0013` (RS232) and an `event` handler. Then:

```bash
sudo evtest
```

Pick "CalComp DrawingBoard III" and use the tools. In the default mouse mode:

| Action | Events |
|---|---|
| Pen or puck in range, moving | `ABS_X`, `ABS_Y` |
| Pen tip / lower side / upper side button | `BTN_LEFT` / `BTN_MIDDLE` / `BTN_RIGHT` |
| Puck button 0 / 1 / 3 | `BTN_LEFT` / `BTN_MIDDLE` / `BTN_RIGHT` (others: table below) |
| Tool lifted away | any held buttons released about 150 ms later; the pointer stays put |

The **pressure pen** (black ring) has its own device, "CalComp DrawingBoard III
Pressure Pen": `BTN_TOOL_PEN` while it's in range, `BTN_TOUCH` and
`ABS_PRESSURE` (0–1023) when the tip is pressed.

With `tablet_mode=1` you get `BTN_TOOL_PEN`, `BTN_TOUCH`, `BTN_STYLUS`/`STYLUS2`
and `MSC_SERIAL` (1 = pen, 2 = puck) instead (see "Tablet mode" below).

Coordinates are 0–17999 × 0–11999 (for the 34180), with the origin top-left
and a resolution of 39 units/mm (1000 lpi). By default the whole tablet maps to
the whole desktop. To use only part of the tablet, see "Active area".

## Unload

Stop the attach helper with Ctrl-C (the input device disappears), then:

```bash
sudo rmmod calcomp_drv
```

## Install permanently (starts automatically)

```bash
sudo apt install dkms
sudo ../packaging/install.sh
```

This sets up:

- **The module through DKMS** (`/usr/src/calcomp_drv-0.1`), so it's rebuilt
  automatically when Debian installs a new kernel. Without DKMS, use
  `install.sh --no-dkms` and re-run it after every kernel update.
- **`/usr/local/sbin/calcomp-attach`**, the attach helper.
- **`calcomp-attach@.service`**: a udev rule starts `calcomp-attach@ttyUSB0`
  whenever a supported USB-serial adapter appears (PL2303, or FTDI FT232R or
  FT231X, which haven't been tried with this tablet yet), at boot or on hot-plug,
  and systemd stops it when the adapter is unplugged. The same rule stops
  ModemManager from probing the port.
- **`serport`** loads at boot (`/etc/modules-load.d/`).

Afterwards, check:

```bash
systemctl status 'calcomp-attach@*'
journalctl -u 'calcomp-attach@*' -b
```

If the tablet is switched off and on while the driver is attached, it goes back to
its Default format 23. The driver notices this as soon as a tool is in range, and
switches it to format 21 again within about 1.5 seconds (`dmesg` says so). If the
tablet doesn't obey after three tries, the driver goes on in format 23, without
pressure. The same happens if the tablet is only switched on after the adapter was
attached; it then has the fallback size, because the size query went unanswered.

To set module parameters permanently, create
`/etc/modprobe.d/calcomp-drawingboard.conf`, for example:

```
options calcomp_drv prox_timeout_ms=200
```

To remove everything: `sudo ../packaging/uninstall.sh`.

The udev rule matches **any** adapter with one of those chips. If you use
other devices with the same chip (FTDI chips are common), pin the rule to the
tablet's adapter: by serial number for FTDI, by USB port for PL2303. Both are
described in `packaging/99-calcomp-drawingboard.rules`.

**A PL2303 adapter that drops off USB** after an hour or two, with a clean
`USB disconnect` and no errors in `journalctl -k`, and that doesn't come back
until it's replugged, is a known failure of cheap (often clone) PL2303 chips.
Software can't revive it, because ordinary ports can't cut its power. Use an FTDI
adapter instead.

## Module parameters

| Parameter | Default | Meaning |
|---|---|---|
| `tablet_mode` | N | N: absolute mouse. Y: pen tablet (see "Tablet mode") |
| `pressure_pen` | Y | Report the pressure pen as a separate pen tablet (see "Pressure pen"). N: it acts like the click pen, without pressure. No effect in tablet mode or with `send_init=N` |
| `pressure_curve` | 0 | −100 to 100. Above 0, light touches count less (press harder for the same line); below 0, they count more. Live-changeable |
| `prox_timeout_ms` | 150 | Treat the tool as gone after this long without a packet (releases buttons; in tablet mode, proximity out). Live-changeable |
| `puck_keys` | see below | 16 comma-separated key codes for puck buttons 0–F. Leave unset (or 0) for the mode's default |
| `area_x0`, `area_y0`, `area_x1`, `area_y1` | whole tablet | **Active area**: the rectangle (in counts, origin top-left) that maps onto the whole screen; positions outside it stick to its edge. `x1`/`y1` = 0 means the far edge. Live-changeable |
| `max_x`, `max_y` | 0 = ask the tablet | Override the size if the `ESC%VS` query fails (the fallback is 18000×12000) |
| `reset_on_attach` | Y | Send XON + `ESC%VR1` (recall the Default bank) before configuring. Note: if you ever press the menu strip's Save Default key, this recalls *your* saved setup |
| `send_init` | Y | Set to N if the tablet must not be reconfigured (it must already stream format 23) |
| `cmd_delay_ms` | 250 | Pause after each setup command |
| `tap_click`, `tap_move`, `tap_hold_ms` | Y, 40, 300 | Tablet mode only, see below |
| `puck_as_mouse` | N | Tablet mode only: report the puck as `BTN_TOOL_MOUSE` (libinput ignores that on non-Wacom tablets) |

Parameters are read when the tablet attaches. To set them permanently, put
them in `/etc/modprobe.d/calcomp-drawingboard.conf`, for example
`options calcomp_drv prox_timeout_ms=200`, then reinstall or re-plug.

Default puck button mapping. Button 0 (the manual's "pick" button) and button
3 are the large buttons on opposite sides of the top row:

| Puck | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8–F |
|---|---|---|---|---|---|---|---|---|---|
| Mouse mode | LEFT | MIDDLE | SIDE | RIGHT | EXTRA | FORWARD | BACK | TASK | BTN_0–BTN_7 |
| Tablet mode | TOUCH | STYLUS | SIDE | STYLUS2 | EXTRA | FORWARD | BACK | TASK | BTN_0–BTN_7 |

All 16 buttons were checked on a real tablet: in format 21 (the default) through the
driver, and in format 23 (`pressure_pen=0`) with recorded packets.

`BTN_SIDE` … `BTN_TASK` are the extra mouse buttons, often "back"/"forward"
in browsers. `BTN_0`–`BTN_7` show up in `evtest` but most desktops ignore them.
To remap, pass all 16 codes, for example
`puck_keys=272,274,273,275,276,277,278,279,256,257,258,259,260,261,262,263`
(LEFT, RIGHT, MIDDLE, SIDE for buttons 0–3; the codes are in
`linux/input-event-codes.h`). In mouse mode, tablet codes (`BTN_TOOL_*`,
`BTN_TOUCH`, `BTN_STYLUS*`) are rejected, because they'd make the device a
tablet again.

## Active area

The `area_*` parameters pick the rectangle of the tablet that is stretched over
the screen. Coordinates are in counts (1000 per inch), origin top-left. Use it
to match the screen's shape, or to avoid a damaged strip. Try values live:

```bash
echo 1000  | sudo tee /sys/module/calcomp_drv/parameters/area_x0
echo 17000 | sudo tee /sys/module/calcomp_drv/parameters/area_x1
echo 6700  | sudo tee /sys/module/calcomp_drv/parameters/area_y1
```

When you're happy with it, make it permanent in
`/etc/modprobe.d/calcomp-drawingboard.conf`:

```
options calcomp_drv area_x0=2200 area_x1=15800 area_y0=1000 area_y1=6700
```

**The author's tablet** has two faulty strips of the sensing grid across the
full width, at y ≈ 600–950 and y ≈ 6800–7600 (0.6"–0.95" and 6.8"–7.6" from the
top): the position sticks and then jumps. The clean area between them, cut to a
2992×1253 ultrawide screen's 2.39:1 shape, is x 2200–15800, y 1000–6700
(13.6" × 5.7").

To use the rest of the board as menu buttons instead, leave the area at 0 and
use the `menud` daemon (`../menud/README.md`), which does this mapping itself.

### Finding faulty strips: `tools/scan_bands.py`

Old tablets can have a damaged wire in the sensing grid: along that strip the
pointer sticks and then jumps, the same in every application. To check yours
and get a suggested area, run this with the driver attached:

```bash
sudo python3 ../tools/scan_bands.py --screen 2992x1253
```

Use your own screen size in pixels; leave `--screen` out for the largest clean
area. It guides you through six slow sweeps: top to bottom at the left, middle
and right, then left to right at the top, middle and bottom. It reports any
strips and prints the `area_*` commands and modprobe.d line to use. During the
scan the area is reset to the whole tablet, then restored. A strip only counts
if at least two of the three sweeps crossing it skip it, so one hurried sweep
doesn't cause a false alarm. `--axis y` does only the top-to-bottom sweeps.

To analyse a saved `evtest` log instead:
`python3 ../tools/scan_bands.py --replay sweep.log --axis y`.

## How it behaves, and why

The details are in `../NOTES.md`.

- **Mouse mode is the default** because KDE's handling of tablet input left
  window controls and app buttons ignoring left clicks, however they were sent
  (tip, a `BTN_LEFT` tool button, or KDE's pen-button rebinding). With real mouse
  buttons everything works: clicks, double-clicks, menus, dragging, and drawing
  in GIMP with the left button held. The click pen and the puck have no pressure
  or tilt, so little is lost. KDE's Drawing Tablet page doesn't list it in this mode.
- **The setup commands** come from GTCO's command reference
  (summarised in `docs/TABLET.md`). On attach the driver first sends XON and
  `ESC%VR1` (recall the Default setup), because the tablet obeys single-byte
  commands at any time, and line noise from plugging the adapter in can leave it
  stopped or misconfigured. Then it sets format 23 and 1000 lpi, runs the ID and
  size queries in incremental run mode (quiet while a tool rests), switches to
  format 21 with pressure at 100 packets/s (unless `pressure_pen=0`), and finishes
  with plain run mode (`ESC%R`), which streams continuously while a tool is in
  range.
- **Tool gone:** out-of-proximity reports are off, so the tablet just stops
  sending when the tool leaves. After `prox_timeout_ms` without packets the
  driver releases any held buttons. The tablet sends every 8–10 ms, but USB-serial
  adapters deliver in bursts (gaps of 16–40 ms are normal, with occasional
  60–120 ms dropouts), so the default is 150 ms. If strokes break up, check the
  pen's batteries first. A higher value bridges longer pauses, but as a straight
  line, and can join separate letters.
- **One puck button at a time:** the puck sends a button number, not a
  bitmask. Holding two buttons reports only one of them.
- **Y is flipped:** the tablet's origin is bottom-left, and input devices use
  top-left.
- Out of scope: the menu strip (it configures the tablet itself), ASCII and
  other output formats, and tilt pens.

### Pressure pen

In output format 21 the tablet says which tool is in range, even while it
hovers: pressure pen, ordinary pen, or puck. The driver uses that to switch by
itself. The ordinary pen and the puck drive the mouse device. The pressure pen
drives a second device, a pen tablet with pressure. They have to be separate,
because a device with pen events is no longer treated as a mouse.

- The tablet sends 64 pressure steps, and this pen reaches the top ones with a
  fairly light press. If lines get thick too fast, try a positive curve while
  drawing: `echo 50 | sudo tee /sys/module/calcomp_drv/parameters/pressure_curve`.
- In GIMP, choose a brush dynamic that uses pressure, such as "Pressure Size", and
  check that the pen is enabled under Edit → Input Devices.
- The tablet runs at 100 packets/s in format 21. At the usual 125 the longer packets
  nearly fill the 9600 baud line, and a PL2303 adapter then delivers them in lumps
  every 70 ms. `tools/rate_test.py` measures this for your adapter.
- libinput takes 50 ms without events for the pen leaving, so the driver repeats
  `MSC_SERIAL` during gaps, until `prox_timeout_ms`.
- After a quick lift the pen goes out of range, and when it returns the tablet can
  repeat the old pressure for a few packets. The driver can't tell that from a real
  touch, so two quick strokes can be joined.
- Format 21 has pressure in place of the button byte, so the pressure pen's side
  buttons aren't reported.
- KDE limits pen tablets: tip taps may not click window controls and some
  buttons. Use the click pen or the puck for those, or `pressure_pen=0`.

### Tablet mode (`tablet_mode=1`)

Reports a pen tablet: the pen and the puck are both `BTN_TOOL_PEN` tools, told
apart by `MSC_SERIAL` (1 = pen, 2 = puck), with the tip as `BTN_TOUCH` and
side buttons as `BTN_STYLUS`/`BTN_STYLUS2`. KDE's Drawing Tablet page lists
it; set its **pen button 1** to middle-click and **pen button 2** to right-click.
Known limits under KDE: tip taps don't click pop-up menus or window controls,
and a pen's `BTN_RIGHT`/`BTN_MIDDLE` are ignored. Details:

- **Pen or puck?** The packet only identifies the tool while one of its buttons
  is down. Until then the driver assumes the last tool it identified, starting
  with the pen. When the guess turns out wrong, it ends the old tool first.
- **A serial number with every packet:** a tool held perfectly still produces
  identical positions, which the input layer filters out. Without `MSC_SERIAL`
  in every report, libinput would see 50 ms of silence, assume the tool left,
  and keep forcing it out and back in.
- **The puck is a second pen:** libinput turns off mouse and lens tools on
  non-Wacom tablets, so a `BTN_TOOL_MOUSE` puck could never move the pointer.
- **Tap = click, drag = stroke** (`tap_click`): a tip press is held back. If it's
  released without moving, the driver sends a `BTN_LEFT` click (for KDE menus).
  If it moves more than `tap_move` (40 counts, about 1 mm), or is held for
  `tap_hold_ms` (300 ms), it becomes `BTN_TOUCH`, so GIMP draws and drags work.
  The first ~1 mm of a stroke is lost, and a quick tap in GIMP is a click, not
  a dot. `tap_click=0` gives the raw tip.

## Troubleshooting

- **The tablet was switched off and on, and nothing moves after a few seconds:**
  restart the driver: `sudo systemctl restart calcomp-attach@ttyUSB0`.
- **Fast strokes break up:** first replace the pen's batteries and clean the
  contacts. A weak pen loses its signal for 80–300 ms at a time; with fresh cells
  both test pens had no pauses at all. `tools/stroke_test.py --loops` measures it.
- **No pressure:** `pressure_pen` must be Y and `tablet_mode` N (in
  `/sys/module/calcomp_drv/parameters/`), and "CalComp DrawingBoard III Pressure Pen"
  must be in `/proc/bus/input/devices`. `tools/pressure_test.py` shows whether the
  pen sends pressure at all.
- **No events, and the tablet's power light blinks:** the tool isn't sensed.
  Press a button to wake it (tools sleep after 1–5 min), or replace the
  batteries (pen: two 393 silver-oxide cells; cordless puck: two AAA).
- **`can't switch ... line discipline`:** run the helper as root and load
  `serport`.
- **The device appears but doesn't move:** check `dmesg`. A
  "no valid size reply" warning means the setup commands may have been
  ignored. The menu strip's Bank B key 8 can disable host commands.
  Restore the Default setup (Config/Exit → Restore Default → Config/Exit) and
  re-attach.
- **Garbage right after plugging the adapter in:** ModemManager may be
  probing the port. Re-attach, or tell ModemManager to ignore the adapter with
  a udev rule (`ENV{ID_MM_DEVICE_IGNORE}="1"`; the packaged rule already
  does this for the supported adapters).

## Files

- `calcomp_drv.c`: the driver
- `calcomp_proto.h`: packet decoding, shared with the userspace test
- `Kbuild`, `Makefile`: out-of-tree build (`make`, `make test`, `sudo make install`)
- `test/`: decoder tests for formats 21 and 23 against the captures in `../captures`
- `../tools/calcomp_attach.py`: attach helper (the `inputattach` equivalent)
- `dkms.conf`, `../packaging/`: permanent install (DKMS, systemd service, udev rule, install/uninstall scripts)
- `../tools/scan_bands.py`: finds faulty strips in the sensing grid and suggests an active area
- `../tools/gaps.py`: measures pauses in the packet stream in format 23, for tuning `prox_timeout_ms`
- `../tools/pressure_test.py`: is this pen pressure sensitive, and in which formats?
- `../tools/tool_id_test.py`: records what tells the pressure pen, click pen and puck apart
- `../tools/rate_test.py`: how evenly packets arrive at several formats and rates
- `../tools/stroke_test.py`: does a pen lose its signal while writing (`--loops`: without lifting; `--pen pressure|click`)?
- `../tools/format_loss_test.py`: compares the click pen's signal loss in formats 23 and 21

`gaps.py` and the tools below it need the port, so stop the driver first and start it again afterwards:

```bash
sudo systemctl stop calcomp-attach@ttyUSB0
python3 tools/stroke_test.py --loops        # from the project folder
sudo systemctl start calcomp-attach@ttyUSB0
```
