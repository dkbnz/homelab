#!/usr/bin/env python3
"""Build Broadlink-format IR codes for the Carrier N25043 heat pump (Toshiba AC protocol).

Frame (9 bytes, MSB first, sent twice):
  f2 0d 03 fc 01 TT MF 00 CK
  TT = (temp - 17) << 4             17..30 C
  MF = fan << 5 | mode              mode: 0 auto, 1 cool, 2 dry, 3 heat, 4 fan_only, 7 off
                                    fan:  0 auto, 2..6 lowest..highest
  CK = XOR of the first 8 bytes

Codes are made by rewriting the bit spaces in a code learned from the real remote
(TEMPLATE), so timings match what the ZG-IR01 blaster recorded.

  toshiba_ir.py decode <code>          print the frames in a learned code
  toshiba_ir.py code <mode> <temp> <fan>  print one code (fan: auto or 1-5)
  toshiba_ir.py smartir > 9001.json    write the SmartIR climate code file
"""
import base64, json, sys

# Heat 21 C, fan auto, learned from the remote with the ZG-IR01 on 2026-12-02.
TEMPLATE = None  # filled from template.txt next to this file

MODES = {"auto": 0, "cool": 1, "dry": 2, "heat": 3, "fan_only": 4, "off": 7}
FANS = {"auto": 0, "1": 2, "2": 3, "3": 4, "4": 5, "5": 6}   # remote: auto + 5 bars
ONE_SPACE, ZERO_SPACE = 51, 14   # Broadlink ticks (1/32768 s): ~1556 us, ~427 us
MIN_T, MAX_T = 17, 30


def to_ticks(code):
    b = base64.b64decode(code.strip())
    d, out, i = b[4:], [], 0
    while i < len(d):
        v = d[i]; i += 1
        if v == 0:
            v = int.from_bytes(d[i:i + 2], "big"); i += 2
        out.append(v)
    return out


def from_ticks(ticks):
    body = b"".join(bytes([t]) if 0 < t < 256 else b"\x00" + t.to_bytes(2, "big") for t in ticks)
    # The ZG-IR01 sets the length field to the full packet length.
    return base64.b64encode(b"\x26\x00" + (len(body) + 4).to_bytes(2, "little") + body).decode()


def bit_slots(ticks):
    """Indexes of the space ticks that carry data bits, grouped per frame."""
    frames, cur = [], []
    for j in range(0, len(ticks) - 1, 2):
        mark, space = ticks[j], ticks[j + 1]
        if mark > 100:                      # header mark (~4.2 ms) starts a frame
            if cur: frames.append(cur)
            cur = []
        elif space < 80:                    # data bit
            cur.append(j + 1)
        else:                               # long gap ends a frame
            if cur: frames.append(cur)
            cur = []
    if cur: frames.append(cur)
    return frames


def decode(code):
    t = to_ticks(code)
    return [bytes(int("".join("1" if t[s] > 30 else "0" for s in f[k:k + 8]), 2)
                  for k in range(0, len(f) // 8 * 8, 8)) for f in bit_slots(t)]


def frame(mode, temp, fan):
    temp = min(max(temp, MIN_T), MAX_T)
    b = [0xF2, 0x0D, 0x03, 0xFC, 0x01, (temp - MIN_T) << 4, FANS[fan] << 5 | MODES[mode], 0x00]
    ck = 0
    for x in b: ck ^= x
    return bytes(b + [ck])


def code(mode, temp, fan):
    t = to_ticks(TEMPLATE)
    bits = "".join(f"{x:08b}" for x in frame(mode, temp, fan))
    for f in bit_slots(t):
        assert len(f) == 72, f"template frame has {len(f)} bits"
        for slot, bit in zip(f, bits):
            t[slot] = ONE_SPACE if bit == "1" else ZERO_SPACE
    return from_ticks(t)


def smartir():
    temps = [str(x) for x in range(MIN_T, MAX_T + 1)]
    cmds = {"off": code("off", 24, "auto")}
    for m in ("heat", "cool", "auto"):
        cmds[m] = {f: {t: code(m, int(t), f) for t in temps} for f in FANS}
    # dry and fan_only ignore the set temperature on this protocol; SmartIR still wants one per temp
    # dry runs the fan on auto whatever the remote says, so every fan choice sends the auto code
    cmds["dry"] = {f: {t: code("dry", int(t), "auto") for t in temps} for f in FANS}
    cmds["fan_only"] = {f: {t: code("fan_only", 24, f) for t in temps} for f in FANS}
    return {
        "manufacturer": "Carrier",
        "supportedModels": ["N25043 (remote)"],
        "supportedController": "MQTT",
        "commandsEncoding": "Raw",
        "minTemperature": MIN_T,
        "maxTemperature": MAX_T,
        "precision": 1,
        "operationModes": ["heat", "cool", "dry", "fan_only", "auto"],
        "fanModes": list(FANS),
        "commands": cmds,
    }


if __name__ == "__main__":
    import os
    TEMPLATE = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "template.txt")).read().strip()
    a = sys.argv[1:]
    if a[:1] == ["decode"]:
        print([f.hex(" ") for f in decode(a[1])])
    elif a[:1] == ["code"]:
        print(code(a[1], int(a[2]), a[3]))
    elif a[:1] == ["smartir"]:
        print(json.dumps(smartir(), indent=1))
    else:
        print(__doc__)
