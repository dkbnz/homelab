#!/usr/bin/env python3
"""Floor plan for the Sensors dashboard.

Writes floorplan.svg (served by HA as /local/floorplan.svg) and prints the
picture-elements card JSON that overlays live entities on it.

Geometry is in mm from the floor plan dimensions. Origin is the outside top-left
corner of the house; the deck runs along the bottom (south) edge.

  floorplan.py svg  > floorplan.svg
  floorplan.py card > floorplan-card.json
"""
import json, sys

W, H = 12070, 9060          # outside walls
EXT, INT = 160, 90          # wall thickness
DECK = 1500                 # deck depth below the house
VX, VY, VW, VH = -300, -300, W + 600, H + DECK + 600

# Rooms: name, x1, y1, x2, y2 (inside faces), label y (None = near the top)
# The plan's left-wall dimensions don't sum to 9060, so Bed 2 runs down to the
# wardrobe line as drawn.
ROOMS = [
    ("Bed 2 · Office",        160, 160, 2770, 3630, None),
    ("Laundry / WC",         2860, 160, 4860, 2520, None),
    ("Bath",                 4950, 160, 7090, 2520, None),
    ("Hallway",              2860, 2610, 7090, 3630, 3000),
    ("Bed 1 · Main bedroom",  160, 3720, 4030, 8900, 5750),
    ("Bed 3 · Guest",        4120, 3720, 7090, 8900, 5650),
    ("Lounge / Kitchen",     7180, 160, 11910, 8900, None),
]
FIXTURES = [  # label, x1, y1, x2, y2
    ("Wardrobe", 160, 3720, 3015, 5200),
    ("Wardrobe / cupboard", 5100, 3720, 7090, 5100),
    ("Island", 8700, 1960, 10870, 3020),
    ("Fire", 9320, 4470, 10210, 5370),
]
# Openings on the outside walls: id, wall, start, end (mm along that wall)
OPENINGS = [
    ("office_window",  "top",    850, 1700),
    ("bath",           "top",   6170, 7150),
    ("kitchen",        "top",   8790, 10640),
    ("side_door",      "right", 2700, 4400),
    ("bedroom_slider", "bottom", 270, 2770),
    ("guest_window",   "bottom", 5040, 6850),
    ("front_door",     "bottom", 9620, 11440),
    ("main_wardrobe",  "left",  4345, 5150),
    ("main_window",    "left",  5640, 6650),
]
# Internal doors: id, x1, y1, x2, y2 (the gap cut through the wall)
DOORS = [
    ("office_door",  2770, 2750, 2860, 3500),   # Bed 2 -> hallway
    ("main_door",    3150, 3630, 3700, 3720),   # Bed 1 -> hallway
    ("guest_door",   4300, 3630, 5100, 3720),   # Bed 3 -> hallway (the 980 passage)
    ("hallway_door", 7090, 2750, 7180, 3500),   # hallway -> lounge/kitchen
]
# Contact sensors: entity, name, opening or door id
CONTACTS = [
    ("binary_sensor.front_door_contact", "Front door", "front_door"),
    ("binary_sensor.side_door_contact", "Side door", "side_door"),
    ("binary_sensor.bedroom_slider_contact", "Bedroom slider", "bedroom_slider"),
    ("binary_sensor.main_bedroom_contact", "Main bedroom", "main_door"),
    ("binary_sensor.guest_bedroom_contact", "Guest bedroom", "guest_door"),
    ("binary_sensor.office_contact", "Office", "office_door"),
    ("binary_sensor.hallway_contact", "Hallway", "hallway_door"),
]


def opening_mid(oid):
    door = next((d for d in DOORS if d[0] == oid), None)
    if door:
        _, x1, y1, x2, y2 = door
        return (x1 + x2) / 2, (y1 + y2) / 2
    _, wall, a, b = next(o for o in OPENINGS if o[0] == oid)
    m = (a + b) / 2
    return {"top": (m, EXT / 2), "bottom": (m, H - EXT / 2),
            "left": (EXT / 2, m), "right": (W - EXT / 2, m)}[wall]


def pct(x, y):
    return {"left": f"{(x - VX) / VW * 100:.2f}%", "top": f"{(y - VY) / VH * 100:.2f}%"}


def svg():
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{VX} {VY} {VW} {VH}" width="{VW // 10}" height="{VH // 10}" '
         f'font-family="Roboto, Helvetica, Arial, sans-serif">',
         f'<rect x="{VX}" y="{VY}" width="{VW}" height="{VH}" fill="#111111"/>']
    # deck
    o.append(f'<rect x="0" y="{H}" width="{W}" height="{DECK}" fill="#2a2219" stroke="#4a3b2a" stroke-width="30"/>')
    for x in range(300, W, 300):
        o.append(f'<line x1="{x}" y1="{H}" x2="{x}" y2="{H + DECK}" stroke="#3a2f22" stroke-width="20"/>')
    o.append(f'<text x="{W - 250}" y="{H + DECK - 250}" text-anchor="end" font-size="300" fill="#7a6a55">Deck</text>')
    # house shell
    o.append(f'<rect x="0" y="0" width="{W}" height="{H}" fill="#3a3a3a"/>')
    for name, x1, y1, x2, y2, _ in ROOMS:
        o.append(f'<rect x="{x1}" y="{y1}" width="{x2 - x1}" height="{y2 - y1}" fill="#1c1c1c"/>')
    # internal doors: a gap in the wall with a thin line for the door
    for _, x1, y1, x2, y2 in DOORS:
        o.append(f'<rect x="{x1}" y="{y1 - 5}" width="{x2 - x1}" height="{y2 - y1 + 10}" fill="#1c1c1c"/>')
        if x2 - x1 > y2 - y1:
            o.append(f'<line x1="{x1}" y1="{(y1 + y2) / 2}" x2="{x2}" y2="{(y1 + y2) / 2}" stroke="#7d93b0" stroke-width="40"/>')
        else:
            o.append(f'<line x1="{(x1 + x2) / 2}" y1="{y1}" x2="{(x1 + x2) / 2}" y2="{y2}" stroke="#7d93b0" stroke-width="40"/>')
    for label, x1, y1, x2, y2 in FIXTURES:
        fill = "#5a2e1e" if label == "Fire" else "#232323"
        o.append(f'<rect x="{x1}" y="{y1}" width="{x2 - x1}" height="{y2 - y1}" fill="{fill}" '
                 f'stroke="#3a3a3a" stroke-width="30"/>')
        o.append(f'<text x="{(x1 + x2) / 2}" y="{(y1 + y2) / 2 + 90}" text-anchor="middle" '
                 f'font-size="240" fill="#6f6f6f">{label}</text>')
    for name, x1, y1, x2, y2, ly in ROOMS:
        ty = ly or y1 + 700
        o.append(f'<text x="{(x1 + x2) / 2}" y="{ty}" text-anchor="middle" font-size="300" '
                 f'font-weight="500" fill="#9b9b9b">{name}</text>')
    # openings drawn as a light gap in the outside wall
    for _, wall, a, b in OPENINGS:
        if wall in ("top", "bottom"):
            y = 0 if wall == "top" else H - EXT
            o.append(f'<rect x="{a}" y="{y}" width="{b - a}" height="{EXT}" fill="#4f8fd6"/>')
        else:
            x = 0 if wall == "left" else W - EXT
            o.append(f'<rect x="{x}" y="{a}" width="{EXT}" height="{b - a}" fill="#4f8fd6"/>')
    o.append('</svg>')
    return "\n".join(o)


def card():
    def label(entity, x, y, size="14px", prefix=""):
        return {"type": "state-label", "entity": entity, "prefix": prefix, "style": {
            **pct(x, y), "color": "var(--primary-text-color)", "font-size": size,
            "font-weight": "500", "white-space": "nowrap", "padding": "0"}}

    els = []
    for entity, name, where in CONTACTS:
        x, y = opening_mid(where) if isinstance(where, str) else where
        els.append({"type": "state-icon", "entity": entity, "title": name,
                    "tap_action": {"action": "more-info"},
                    "style": {**pct(x, y), "--mdc-icon-size": "26px",
                              "background": "rgba(17,17,17,0.85)", "border-radius": "50%"}})
    # heat pump: mode icon opens the climate controls, room readings below it
    els.append({"type": "state-icon", "entity": "climate.main_bedroom_heat_pump", "title": "Heat pump",
                "tap_action": {"action": "more-info"},
                "style": {**pct(2100, 6700), "--mdc-icon-size": "36px"}})
    els.append(label("climate.main_bedroom_heat_pump", 2100, 7350, "13px"))
    els.append(label("sensor.main_bedroom_heat_pump_temperature", 1550, 7950, "20px"))
    els.append(label("sensor.main_bedroom_heat_pump_humidity", 2750, 7950, "16px"))
    # outdoor sensor on the deck
    els.append({"type": "icon", "icon": "mdi:thermometer", "entity": "sensor.outdoor_temperature",
                "tap_action": {"action": "more-info"},
                "style": {**pct(4600, H + DECK / 2), "color": "var(--secondary-text-color)", "--mdc-icon-size": "22px"}})
    els.append(label("sensor.outdoor_temperature", 5550, H + DECK / 2, "20px"))
    els.append(label("sensor.outdoor_humidity", 6650, H + DECK / 2, "16px"))
    return {"type": "picture-elements", "image": "/local/floorplan.svg?v=6",
            "dark_mode_image": "/local/floorplan.svg?v=6", "elements": els}


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "svg":
        print(svg())
    elif what == "card":
        print(json.dumps(card(), indent=2))
    else:
        print(__doc__)
