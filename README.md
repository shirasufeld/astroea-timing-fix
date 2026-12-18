# AstroEA Timing Fix for CrossOver

**ASTRONEER Early Access 2017 Edition** can crash on startup in CrossOver when the D3D11 timestamp frequency is below 1 MHz. This patch corrects the timestamp conversion in `AstroEA.exe`.

## Cause

On an M5 Pro Mac running CrossOver, the game crashed four times with the same two entries in `AstroEA/AstroEA/Saved/Logs/AstroEA.log`.

```text
GPU Timing Frequency: 0.001000
Unhandled Exception: EXCEPTION_INT_DIVIDE_BY_ZERO
```

The logged frequency of 0.001 MHz corresponds to 1,000 ticks per second. The game divides the tick rate by 1,000,000 to get ticks per microsecond. With integer division, that gives zero.

All four minidumps showed the render thread dividing 30 by zero at `AstroEA.exe+0x14D2294`. Multiplying before dividing gives the correct time in microseconds.

```text
Original    30 / (1000 / 1000000) = 30 / 0
Patched     (30 × 1000000) / 1000 = 30000 µs
```

The multiplication uses a 128-bit intermediate result. The query fails if the frequency is zero or the quotient exceeds 64 bits. Other query types are unchanged.

The other graphics backends in CrossOver didn't hit this division but crashed after the dropship launch. With the backend on Auto and the patch applied, the log still shows a frequency of 0.001000, but the game loads and the dropship launches.

## Usage

`astroea_fix.py` runs on macOS with Python 3.9 or later and no third-party dependencies. It accepts the ASTRONEER installation folder or the path to `AstroEA/AstroEA/Binaries/Win64/AstroEA.exe`. The launcher at `AstroEA/AstroEA.exe` stays unchanged.

The examples assume a terminal open in the script directory. The game should be closed when applying the patch or restoring the original file.

```sh
GAME="/path/to/steamapps/common/ASTRONEER"
python3 astroea_fix.py status "$GAME"
```

`status` checks the executable and any existing backup without changing files. The script recognizes the two SHA-256 hashes listed below.

`apply` backs up the original as `AstroEA.exe.original-c03e2089.bak` in the same directory and verifies the patched copy before replacing the executable. This requires about 250 MB of free space. The change invalidates the original digital signature.

```sh
python3 astroea_fix.py apply "$GAME"
```

`restore` recovers the original executable from the verified backup and leaves the backup in place.

```sh
python3 astroea_fix.py restore "$GAME"
```

## Supported build

Steam app 361420, build 27271880, Windows x64, Unreal Engine 4.15.2. The executable is 119,396,536 bytes. Only the 45-byte timestamp conversion block and the PE checksum change.

| AstroEA.exe | SHA-256 |
| --- | --- |
| Original | `c03e2089d985c9720d8f2dab06dd42a1914d61f12c2a31cf197c00fda3481aef` |
| Patched | `2a9489d332a528aa15d60a326214880c46f236edc25fc15e80c5adf2687f6aff` |

Codex Astra6.3 analyzed the crash logs and minidumps and wrote the patch. Claude Fable 5.2 reviewed it against the executable and the later logs and fixed the script's backup cleanup.

The [MIT license](LICENSE) covers the patching tool. This repository contains no game files.
