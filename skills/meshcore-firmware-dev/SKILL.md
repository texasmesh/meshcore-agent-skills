---
name: meshcore-firmware-dev
description: >-
  Guide for building, testing, flashing, and contributing to MeshCore C++ firmware
  via PlatformIO. Use when selecting board environments, building companion/repeater/room-server/sensor/KISS
  targets, running native GoogleTest suites, creating new hardware variants, or flashing ESP32/nRF52/RP2040/STM32 nodes.
---

# MeshCore C++ Firmware Development

Authoritative workflow for the `MeshCore` PlatformIO firmware repository (`v1.18.0` / `FIRMWARE_VER_CODE = 14`).

## 1. Repository Layout & Firmware Roles

- `src/`: Core portable mesh stack (`MeshCore.h`, `Packet.*`, `Dispatcher.*`, `Mesh.*`, `Identity.*`, `Utils.*`) and `src/helpers/` (`BaseChatMesh.*`, `CommonCLI.*`, `RoutingPolicy.*`, `TransportKeyStore.*`, `radiolib/`, platform HALs, `sensors/`, `ui/`).
- `variants/`: Hardware board directories, each shipping its own `platformio.ini` and board header/code (over 600 `[env:...]` targets across 90+ variants).
- `boards/` & `arch/`: Custom PlatformIO board JSONs, linker scripts, and post-build scripts (`merge-bin.py`, `create-uf2.py`, `arch/stm32/build_hex.py`).
- `test/`: GoogleTest native suites (`test_companion_node_prefs`, `test_config_serializer`, `test_kiss_modem`, `test_mesh_tables`, `test_routing_policy`, `test_utf8_helpers`, `test_utils`).

### Reference Firmware Roles (`examples/`)

1. **`companion_radio/`**: Non-repeating client node (unless client-repeat is enabled on allowed freqs: `433000`, `869495`, `918000` kHz default); speaks binary protocol over USB, BLE, Wi-Fi, or Ethernet.
2. **`simple_repeater/`**: Packet forwarder, neighbour table (`MAX_NEIGHBOURS`), ACLs, region/transport filtering, remote CLI, optional RS232/ESP-NOW bridges, optional Ethernet CLI (TCP port 23 on RAK13800).
3. **`simple_room_server/`**: BBS store-and-forward server (`MAX_UNSYNCED_POSTS`, pushes up to 32 unseen posts on login; `set repeat on` exists but is discouraged vs a dedicated repeater).
4. **`simple_sensor/`**: CayenneLPP telemetry/alert node with `TimeSeriesData`, min/max/avg queries, and push subscriptions (`0x08`/`0x09`).
5. **`kiss_modem/`**: Serial KISS TNC bridge (`115200 8N1`, `0xC0`/`0xDB` framing, `SetHardware 0x06` MeshCore extensions, 255B max payload).
6. **`simple_secure_chat/`**: Standalone serial terminal chat client.

## 2. Building & Native Unit Tests

### Direct PlatformIO Commands

```bash
# Build a specific board + role target
pio run -e Heltec_v3_companion_radio_ble

# Generate ESP32 full merged flash image (.bin + -merged.bin)
pio run -t mergebin -e Heltec_v3_companion_radio_ble

# Generate nRF52 UF2 + DFU zip
pio run -t create_uf2 -e RAK_4631_repeater

# Run native GoogleTest unit tests
pio test -e native -e native_kiss_modem -vv
```

### Batch Builds with `build.sh`

`build.sh` clears `out/` on each run and requires `FIRMWARE_VERSION`:

```bash
sh build.sh list
export FIRMWARE_VERSION=v1.18.0
export DISABLE_DEBUG=1   # optional: undefines debug/BLE logging flags
sh build.sh build-firmware RAK_4631_repeater
sh build.sh build-matching-firmwares Heltec_v3
sh build.sh build-companion-firmwares
sh build.sh build-repeater-firmwares
sh build.sh build-room-server-firmwares
sh build.sh build-kiss-radio-firmwares
```

## 3. Coding, Memory & PR Conventions

- **Target branch**: Open pull requests against the **`dev`** branch.
- **No dynamic allocation after boot**: Keep code embedded-concise and avoid dynamic heap allocation after `setup()` / `begin()`.
- **Do not retroactively reformat existing files**: Only format code you author or modify (`CONTRIBUTING.md`).
- **`.clang-format` style**: 2-space indentation (`UseTab: Never`), 110-column limit, `Attach` braces (`BeforeCatch: true`, `BeforeElse: true`), right-aligned pointers, sorted includes.
- **Naming**: `camelCase` functions/variables, `PascalCase` classes, `ALL_CAPS` `#define` constants.
- **Private key export flag**: `CMD_EXPORT_PRIVATE_KEY` (`23`) is disabled by default and requires `-D ENABLE_PRIVATE_KEY_EXPORT=1` if intentionally needed.

## 4. Board Families & Flashing Reference

- Complete board family matrix, artifact types, and flashing/OTA commands: [boards-and-flashing.md](./references/boards-and-flashing.md)
