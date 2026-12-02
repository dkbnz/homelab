# Home Assistant OS (VM 100)

Home Assistant runs as an appliance VM (HAOS), built via the community Proxmox
helper script. Most of its config lives inside the VM and is backed up by HA's own
snapshot mechanism, not this repo. Automations that are worth version-controlling are
captured here.

## Access

- HAOS host shell: `ssh homelab 'qm guest exec 100 -- /bin/sh -c "<cmd>"'`
  (qemu-guest-agent is enabled). Output comes back as `{"out-data": "..."}` JSON.
- The HA config dir is on the HAOS host at
  `/mnt/data/supervisor/homeassistant/` (e.g. `automations.yaml`, `.storage/`).
- The HA container is reachable as `docker exec homeassistant ...` from the HAOS host
  (useful for reading the recorder DB at `/config/home-assistant_v2.db`).
- `ha core check` validates config; `ha core restart` reloads it.

## Key integrations / devices

- **Starlink** integration: throughput/ping/power sensors
  (`sensor.starlink_downlink_throughput`, `sensor.starlink_uplink_throughput`, ... in
  Mbit/s), plus a native `switch.starlink_sleep_schedule`.
- **Zigbee2MQTT** + Mosquitto addons: two Tuya power-monitoring smart plugs,
  `switch.0xa4c138ef31102dc3` and `switch.0xa4c1380d7c843043`, that power the internet.
  Renaming a plug with `homeassistant_rename` changes its entity ID and breaks the
  `history_stats` sensors and automations that reference it.
  Added 2026-12-02:
  - 7 zbeacon DS01 contact sensors: Front door, Side door, Bedroom slider (external);
    Main bedroom, Office, Guest bedroom, Hallway (internal doors onto the hallway).
  - Tuya TS0201 temp/humidity sensor "Outdoor", on the deck.
  - HOBEIAN ZG-IR01 IR blaster "Main bedroom heat pump" (temp/humidity + IR).
- **SmartIR** (custom component, `climate.main_bedroom_heat_pump`), see below.
- ESPHome, HACS addons.

## Zigbee pairing and control: `zigbee.sh`

Runs from the Mac. Talks MQTT to the Mosquitto add-on (192.168.1.40:1883) through a
throwaway `eclipse-mosquitto` container on CT 102. The MQTT password is read from the
Z2M config inside HAOS on the host and never printed.

```shell
proxmox/guests/haos/zigbee.sh devices               # list paired devices
proxmox/guests/haos/zigbee.sh permit 254            # open pairing (254 s is the max)
proxmox/guests/haos/zigbee.sh watch                 # stream join/interview events
proxmox/guests/haos/zigbee.sh rename 0x... "Name"   # renames in Z2M and HA
proxmox/guests/haos/zigbee.sh learn "Main bedroom heat pump"   # learn one IR code
```

## Heat pump: SmartIR + generated IR codes (`smartir/`)

The main bedroom heat pump (Carrier, remote N25043) speaks the Toshiba AC IR
protocol. `toshiba_ir.py` builds every code from one code learned off the real
remote (`template.txt`), so nothing else needs learning. The blaster takes
Broadlink-format base64 on `zigbee2mqtt/<name>/set/ir_code_to_send`.

- `toshiba_ir.py smartir > 9001.json` regenerates the SmartIR code file
  (heat/cool/auto/dry/fan_only, 17-30 C, fan auto + 1-5, off).
- `climate.yaml` is the block appended to `configuration.yaml`.
- Louvre position is not in the protocol's main frame; HA never changes it. Set it
  with the remote.

SmartIR is installed by hand at `/config/custom_components/smartir`, not through
HACS. It is 1.18.1 with the one 1.18.2 code change applied (drop the unused
`async_track_state_change` import, removed from newer HA). HACS will not offer
1.18.2 until HA is >= 2026.11. The 9001 code file is at
`custom_components/smartir/codes/climate/9001.json`; reinstalling SmartIR from HACS
keeps the `codes` directory.

## Sensors dashboard (`dashboards/`, `themes/`)

`/dashboard-sensors` (storage mode) has two views, both on the `Dark` theme
(`themes/dark.yaml` -> `/config/themes/`):

- **Sensors**: door/window contacts, heat pump thermostat, outdoor readings with
  a span picker (`input_select.temperature_span`, a UI helper), batteries.
- **Floor plan**: `floorplan.py` draws `floorplan.svg` to scale (served from
  `/config/www/floorplan.svg`) and prints the picture-elements card that overlays
  the live entities. Sensor positions are lists at the top of the script.

`sensors.json` is the full dashboard config. To change it, edit and save it through
the frontend websocket (`lovelace/config/save`, url_path `dashboard-sensors`), or
paste it into the dashboard's raw config editor.

## Tracked automations

- `internet-idle-automation.yaml` — cut the internet plugs when Starlink is idle
  after midnight, restore at 07:00. Coexists with the in-HA presence automations
  (`presence_plug_off` / `presence_plug_on`) on the same plugs; see the file header.

## Tracked config blocks

- `prometheus-config.yaml` — `prometheus:` integration block appended to
  `configuration.yaml`. Prometheus on CT 102 scrapes `/api/prometheus` with a
  long-lived token; prom2mqtt pushes infra summary sensors back in via
  Mosquitto. See `proxmox/guests/docker/monitoring.md`.
- `http-config.yaml` — `http:` block trusting Caddy on CT 102 as a reverse
  proxy, so http://homeassistant.home works (without it HA 400s proxied
  requests).

To change one: edit the live `automations.yaml`, `ha core check`, `ha core restart`,
then mirror the change back here.
