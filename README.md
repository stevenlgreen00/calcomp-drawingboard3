# CalComp DrawingBoard III on Linux

A Linux driver and tools for the **CalComp (GTCO) DrawingBoard III** serial
digitizer, a large-format tablet from the 1990s. It brings one back to life
as a pointing device on a modern desktop through a USB-serial adapter, with
optional **menu buttons** on the parts of the board outside the drawing area.

![Printed menu template for a 4 × 22 button grid](menud/overlay-preview-page1.png)

- **Kernel driver** (`driver/`): a serio input driver. It sets the tablet up,
  decodes its binary formats 21 and 23, and reports an absolute-position mouse
  (or, optionally, a pen tablet). Pen tip and barrel buttons, and all 16 puck
  buttons, are mapped. It installs through DKMS and starts automatically when
  the adapter is plugged in.
- **Pressure pen:** the tablet says which tool is on it, so a pressure-sensitive
  pen is recognised by itself and works as a pen tablet with pressure, for example
  in GIMP. The click pen and the puck stay a mouse; there's nothing to switch.
- **Tools** (`tools/`): the attach helper (an `inputattach` for CalComp), a
  live byte monitor, a guided capture recorder, a stream-gap meter, a
  scanner that finds faulty strips in an old tablet's sensing grid, and tests for
  pens (pressure, signal loss, weak batteries).
- **Menu daemon** (`menud/`): maps a chosen drawing area onto the screen and
  turns the rest of the board into buttons that send key combos or run
  commands. It's configured with a TOML file, prints a 1:1 template (tiled
  Letter pages or one full-size sheet), and has a measure mode for aligning
  the template.
- **Documentation:** the tablet's specifications, protocol and command set
  ([docs/TABLET.md](docs/TABLET.md)), a step-by-step guide
  ([docs/GUIDE.md](docs/GUIDE.md)), and the full development log
  ([NOTES.md](NOTES.md)).

## Status

Tested on a model 34180 (18" × 12", firmware `70171A 07/14/94 16906-4`) with a
cordless click pen, a cordless pressure pen and a cordless 16-button puck. The
adapter was a Prolific PL2303, on Debian 13 (kernels 7.2 to 7.3) with KDE Plasma
6.3 on Wayland. In daily use: the pointer, clicks, drag and drawing in GIMP,
survival across reboot and replugging, and the menu buttons. The pressure pen was
added in December 2026 and tested in GIMP. Other DrawingBoard III sizes should work: the
driver asks the tablet for its size. The 4-button puck and the corded tools
weren't available to test.

Not confirmed yet: FTDI adapters. They're recommended and set up by the installer,
but none has been tried with this tablet.

Not supported: the tablet's own menu-strip macro keys, ASCII and other output
formats, tilt pens, and the pressure pen's side buttons.

## Quick start

```bash
sudo apt install build-essential linux-headers-$(uname -r) dkms evtest
```

```bash
make -C driver test
```

```bash
sudo packaging/install.sh
```

Switch the tablet on and plug in its USB-serial adapter. The pointer follows the
pen or puck, and a pressure pen works as a pen tablet.
Then follow [docs/GUIDE.md](docs/GUIDE.md) to check for faulty strips, choose
a drawing area, set up a pressure pen, and (optionally) add menu buttons with
`menud`.

## Layout

| Path | |
|---|---|
| [`driver/`](driver/README.md) | kernel driver, decoder tests, DKMS config, module parameters |
| `packaging/` | install/uninstall scripts, systemd service, udev rule |
| `tools/` | attach helper, monitor, capture, gap meter, strip scanner, pen tests (Python, standard library only) |
| [`menud/`](menud/README.md) | menu-button daemon, example layouts, template printing |
| [`docs/TABLET.md`](docs/TABLET.md) | specifications, setups, configuration keys, formats 21 and 23, host commands, quirks |
| [`docs/GUIDE.md`](docs/GUIDE.md) | from unboxing to menu buttons, step by step |
| [`captures/`](captures/README.md) | real-tablet captures used by the tests |
| [`NOTES.md`](NOTES.md) | development log |

## License

GPL-2.0 (see [LICENSE](LICENSE)). The kernel driver has to be GPL-2.0, and
everything else uses the same license for simplicity.

## Credits

- The old X.Org `xf86-input-calcomp` driver (Martin Kroeker) was the starting
  point for the protocol. No code from it is included.
- GTCO CalComp's *DrawingBoard III* user guide and *DrawingBoard III Commands*
  reference are summarised in `docs/TABLET.md`. The PDFs aren't included.
- Written with the help of Claude (Anthropic).
