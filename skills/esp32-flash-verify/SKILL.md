---
name: esp32-flash-verify
description: Flash an ESP-IDF project onto an ESP32 and prove the board is really
  running the new build before trusting any on-device check — right port and board
  (MAC), a flash that actually completed, the boot log's build hash, and a serial
  capture that works without a TTY (`idf.py monitor` doesn't run under Claude Code).
  Use when asked to flash, upload or deploy firmware, read the boot/serial log, check
  something on the board, or when a device test "passed" or "failed" and you need to
  know which firmware it ran against.
metadata:
  author: grappim
  keywords:
  - esp32
  - esp-idf
  - idf.py
  - flash
  - esptool
  - serial log
  - monitor
  - boot log
  - on-device verify
---

Generic ESP-IDF technique, board- and project-agnostic. A project's own `CLAUDE.md`
holds its port, board, log tags and `tools/serial_log.py`; read it first. On this
machine the shared ESP32 facts (each board's MAC and port, part quirks, the longer list
of traps) live in `~/proj/grappim/grappim-watcher/docs/esp32/` — `parts/` and
`FIRMWARE_PLAYBOOK.md`.

**The failure this skill exists for:** a build that never reached the board, followed by
a device check that "passed" against the old firmware. It happened once already: a
case-sensitive `error` filter hid `Error: app partition is too small`, no `Done` was
printed, and nobody noticed. Every step below is there to make that impossible.

## Step 1. Which board, which port

```bash
ls /dev/tty{USB,ACM}* 2>/dev/null
```

- CP2102 / CH340 boards show up as `ttyUSB*`, CH9102F / native-USB ones as `ttyACM*`.
  The project's `CLAUDE.md` says which.
- No port → the board is unplugged (the user unplugs boards to rewire). Ask for it to
  be plugged in; don't build-and-flash into "port is busy or doesn't exist".
- Boards with different USB chips swapped on one port: `udevadm info -q property -n
  <port> | grep ID_MODEL` tells them apart in a second (CP2102 vs CH340's `USB_Serial`).
- ESP32-S3 DevKits have two USB ports, both `ttyACM*`. With the console on UART0, the
  cable must be in the `UART` port (CH343, `ID_MODEL=USB_Single_Serial`). In the native
  `USB` port (`USB_JTAG_serial_debug_unit`) the ROM and bootloader still print, then the
  log stops after `sleep_gpio`: it looks like a hang before `app_main` while the app runs.
- More than one board, or any doubt which one this is: read its identity without
  writing anything, and compare the MAC with the board's part sheet. Do it after
  **every** replug, not once per session: a user rewiring between checks can pick up
  a different board of the same kind without saying so, and a result then lands on
  the wrong unit. `chip-id` resets the board too: if the firmware moves something at
  boot (a motor catching up), wait until it has stopped, or the reset cuts the move.

  ```bash
  . ~/esp/esp-idf/export.sh >/dev/null && esptool -p <port> chip-id
  ```

- Two boards running the same firmware answer to the same mDNS name: power one at a
  time when a check goes over WiFi.

## Step 2. Build and flash, and read the result properly

A project with an over-the-air endpoint (its `CLAUDE.md` says; e.g. a `tools/ota.sh`):
flash over WiFi, no port open, no reset of a running device, and prove the build from
the version its status page reports (Step 4). The cable is for the serial console and
for a new partition table. A cable flash that moves a data partition (adding OTA slots)
must also `esptool erase-region` the data partition's new range: old bytes from another
partition sit there and read back as records.

```bash
. ~/esp/esp-idf/export.sh >/dev/null && idf.py -p <port> build flash 2>&1 | tail -40
```

- Cut the output with `tail`, never `head`: after a new commit CMake reconfigures and
  its lines fill a `head` before esptool's `Done` arrives.
- If you filter the output, filter **case-insensitively**:
  `grep -iE "error|failed|warning|Done|too small"`. A case-sensitive `error` misses
  `Error:`.
- The flash happened only if the output ends with esptool's `Done` (hard reset). No
  `Done` = don't trust what's running, whatever the build said. It may be the old
  firmware, or the new one: a flash that wrote everything and failed at its verify
  step still boots with the new hash, so Step 4 passes. `cmp build/<app>.bin
  build/<app>_flashed.bin` stays different until a flash completes.
- A flash that dies mid-write leaves the board unbootable (`invalid segment length
  0xffffffff`, `No bootable app partitions`). Not a dead board: flash again.
- Transient, retry once: `No serial data received`; `The chip stopped responding`
  while connecting; a port that vanished mid-flash.
- `Serial data stream stopped: Possible serial noise`, or `Unexpected chip magic value`
  on an ESP32 (one bit off `0x00f01d83`) → noise: add `-b 115200`.
- `Verification failed after fast reflash ... Reflashing the whole image` after
  switching between two projects' firmware on one board: harmless, it recovers and
  ends in `Done`.
- `sdkconfig.defaults` only takes effect when `sdkconfig` is regenerated: after
  changing it, delete `sdkconfig` and build again.

## Step 3. Capture the boot log without a TTY

`idf.py monitor` fails here ("Monitor requires standard input to be attached to TTY").
Use the project's `tools/serial_log.py` if it has one, with the IDF python env:

```bash
~/.espressif/python_env/idf*_env/bin/python tools/serial_log.py <seconds> "<regex>"
```

(`PORT=<port>` in the environment picks another port, where the script supports it.)
It resets the board via RTS, reads for N seconds with a capped buffer, greps, and
retries once if nothing arrived. It prints only at the end, so killing it loses the
capture unless it catches SIGTERM/SIGINT (esp32-piano's copy does): a capture the
user may want cut short needs that handler.

No such script? Do the same thing inline (pyserial from the IDF env): open at 115200,
`dtr=False`, pulse `rts` True→False to reset, read in a loop for a fixed time with a
byte cap, then grep. **Don't** run an open-ended pyserial read loop: that once produced
megabytes of garbled, duplicated output that looked exactly like a crash loop while the
board was fine.

- A bounded loop isn't immune: on a CP2102 DevKit, reset captures came back as
  repeated stale chunks (a screenful of `rst:` lines) and half boot lines while the
  board was fine (no kernel USB errors, port not held by anything), with BLE and with
  WiFi firmware alike. The real boot log usually follows the junk, so read past it.
  Don't diagnose the board from such a log; check the effect another way (the PC end
  of the link, the screen).
- Opening the port with pyserial resets an auto-reset board even with DTR/RTS set
  false before `open()`: every capture is a reboot, which also drops its BLE/WiFi
  connection. A program that must not reset it (a PC daemon on the port): raw
  `open()`, then clear RTS before DTR with `TIOCMBIC` (DTR first pulls EN low). Two
  opens that way didn't reset a CP2102 DevKit (no boot banner, uptime ran on).
  Console commands written right after a resetting `open()` land during boot and are
  lost silently: wait for a line the firmware prints when it's ready, and check the
  command's echo is in the output before trusting the result.
- A daemon holding the port makes esptool and captures fail or read garbage: have it
  take the port with `TIOCEXCL` (esptool then says busy) and stop it around a flash.
- Always include `overflow|Guru|Backtrace|rst:|BROWNOUT` in the regex, or a panic or a
  power problem gets filtered out with the noise.
- The first read right after a flash or a replug is sometimes empty: retry once.
- The capture resets the board, so whatever was on screen restarts.

## Step 4. Prove it's the new build

Find the boot log's `app_init` lines:

```
app_init: App version:      <short git hash>[-dirty]
app_init: Compile time:     <date time>
```

The hash must match `git rev-parse --short HEAD` (with `-dirty` if the tree has
uncommitted changes), and the compile time must be from this build. Only then does a
device check say anything about the change.

Both are stamped when **CMake configures**, not on every build: after a change to
sources only, the log keeps the old hash and time although the new code is running
(seen: a test screen on the panel, a boot log naming the previous commit). `idf.py
reconfigure` doesn't fix it when the version string is unchanged (same HEAD, still
`-dirty`): `esp_app_desc.c.obj` isn't rebuilt and the compile time stays a day old.
So check the image itself: the app `.bin` (and the changed file's `.obj`) newer than
the source edit, or a string only the new code has, in `build/<app>.bin`
(`grep -a -c "<string>"`; a whole literal from the source, not text a `printf` format
assembles, which isn't in the binary), and `cmp build/<app>.bin build/<app>_flashed.bin`.

A log file that a restart truncates (a daemon's copy of the serial log): wait for the new hash in it, not for any
familiar line, which can match the old build's log before the restart clears it. A daemon started after the flash can miss
the boot lines altogether: then the proof is `Hash of data verified` + `Done`, the `cmp` above, and the hash in the `.bin`
(`grep -a -c <hash>`).

When opening the port would disturb the device (it resets, and the reset costs
something) and the firmware reports somewhere (a dashboard, an HTTP endpoint), prove
the build from there instead: something only the new code sends showing up after the
flash (a new field or measurement) is the same proof, with no extra reset.

## Step 5. Checks that need the user's hands or eyes

- **Hands** (turn a knob, press a button, plug something): write the steps and end
  the turn; start the capture only after the user says they're ready. Steps written
  and a capture started in the same turn ran while the user wasn't looking and caught
  nothing ("let me know beforehand"). Then capture with a long enough window (~40 s),
  save the whole output (a `tail` cut events off), and read it when it ends. Check that every written
  step shows up in the capture: a step missing from it (the user stopped early, the
  capture ended) is unverified, and the report says which ones.
- **Eyes** (what's on the screen, which way is up, colours): ask. A screen can keep its
  last image across a reset (SSD1306/SSD1315 OLEDs do), and SPI displays have nothing to
  probe. When a capture contradicts what the user sees, believe the user and recheck
  the capture method.

## Step 6. When it looks broken

- Junk or silence right after a **plug-in** looks like a boot loop but can be the PC's side: the first opening of the port came
  up garbled (CP2102, 2026-12-23), a second opening is fine. Compare the uptime in the log (`I (24521)`) with the kernel's
  `now attached` time: if they match, the board ran all along. A daemon on the port should reopen it when nothing readable comes.
- Flaky or odd behaviour on a new board: ask the user for 3V3 to GND with a meter before anything else, with everything wired and running: boards that
  all read 3.3 V bare differed once wired. No self-test sees the supply.
- Serial output is unreadable at every baud but esptool connects: it's whatever
  firmware is on the board (e.g. a factory image), not the wiring. Flash, then look again.
- `A stack overflow in task <name> has been detected` right when a feature first runs
  (an HTTPS fetch + JSON parse is the usual one): that task needs a bigger stack, ~8 KB
  for TLS + cJSON.
- `last reset was a BROWNOUT` / repeated resets under load: the supply sagged
  (overload, weak USB port or cable), not a firmware bug.
- A peripheral misbehaves right after a flash or reset and no wire was touched: resetting the ESP32 doesn't reset the
  other chips. An I2C/SPI chip keeps its registers until its power is cut, so unplug the USB before blaming the wiring
  (an MCP23017 read every input as pressed; a reset didn't help, a replug did). The fix is an init that writes every
  register it relies on, not only those that differ from the chip's power-on values.
- SPI screen dark after rewiring while the log runs clean (`esp_lcd` init "succeeds" with no
  panel: the bus is write-only): backlight glowing = a data line (SCL, SDA, DC, RES, CS);
  fully dark = power, GND or BLK. Ask which before touching firmware; reflashing won't help.
  First ask when it last worked and what was done to it since (soldering, mounting), and
  run the last known-good app on a second board: five firmware experiments (speed, pin
  swap, short check, re-init loop) once came before that, and all were wasted.
- New HTTPS host failing with `No matching trusted root certificate found`: check its
  chain with `openssl s_client -showcerts` before touching the code.

Record a new board-level trap in the project's `CLAUDE.md`, or in the shared ESP32 docs
when it isn't project-specific; if it changes how flashing or capturing is done
everywhere, sharpen this skill instead.
