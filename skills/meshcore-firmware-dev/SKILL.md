---
name: meshcore-firmware-dev
description: >-
  Self-contained guide for building, testing, flashing, and contributing to MeshCore C++
  firmware via PlatformIO. Use when selecting board environments, building companion/repeater/room-server/sensor/KISS
  targets, running native GoogleTest suites, creating variants, or flashing ESP32/nRF52/RP2040/STM32 nodes.
---

# MeshCore C++ Firmware Development

Self-contained reference for the `MeshCore` PlatformIO firmware (`v1.18.0` / `FIRMWARE_VER_CODE = 14`).

## 1. Repository Layout & Firmware Roles

- `src/` & `src/helpers/`: Core mesh stack (`MeshCore.h`, `Packet.*`, `Dispatcher.*`, `Mesh.*`, `Identity.*`, `Utils.*`, `BaseChatMesh.*`, `CommonCLI.*`, `RoutingPolicy.*`, `TransportKeyStore.*`, `radiolib/`, HALs, `sensors/`, `ui/`).
- `variants/`, `boards/`, `arch/`: 90+ board directories (`variants/<board>/platformio.ini`, 600+ `[env:...]` targets), linker scripts, and artifact scripts (`merge-bin.py`, `create-uf2.py`, `arch/stm32/build_hex.py`).
- `test/`: GoogleTest native suites (`test_companion_node_prefs`, `test_config_serializer`, `test_kiss_modem`, `test_mesh_tables`, `test_routing_policy`, `test_utf8_helpers`, `test_utils`).

### Reference Roles (`examples/`)
1. `companion_radio/`: Non-repeating client (unless client-repeat enabled on `433000`, `869495`, `918000` kHz default); speaks binary protocol over USB/BLE/Wi-Fi/Ethernet.
2. `simple_repeater/`: Packet forwarder, `MAX_NEIGHBOURS` table, ACLs, transport filtering, remote CLI, optional RS232/ESP-NOW bridges, optional Ethernet CLI (TCP port 23 on RAK13800).
3. `simple_room_server/`: BBS store-and-forward (`MAX_UNSYNCED_POSTS`, pushes up to 32 unseen posts on login).
4. `simple_sensor/`: CayenneLPP telemetry/alert node (`TimeSeriesData`, min/max/avg, push subscriptions `0x08`/`0x09`).
5. `kiss_modem/`: Serial KISS TNC (`115200 8N1`, `0xC0`/`0xDB`, `SetHardware 0x06`, 255B max payload).
6. `simple_secure_chat/`: Standalone serial terminal chat client.

## 2. PlatformIO Base Environments & Common Boards

- `[arduino_base]`: `RadioLib`, `Crypto@^0.4.0`, `RTClib`, `CayenneLPP@1.6.1`, `115200` baud; defaults `-D LORA_FREQ=869.618 -D LORA_BW=62.5 -D LORA_SF=8`.
- `[esp32_base]` (`espressif32@6.11.0`, `merge-bin.py`), `[esp32c6_base]` (`pioarduino`), `[nrf52_base]` (`nordicnrf52` + `EXTRAFS=1` + `USE_CC310_HW_CRYPTO=1`, `create-uf2.py`), `[rp2040_base]` (`picotool`), `[stm32_base]` (`ststm32@19.7.1`, `build_hex.py`), `[sensor_base]` (`ENV_INCLUDE_GPS=1` + I2C drivers).

| Family | Representative Variants / `[env:...]` | Notes |
|---|---|---|
| **Heltec** | `heltec_v2`, `heltec_v3` (`Heltec_v3_*`), `heltec_v4`, `heltec_t114`, `heltec_wireless_paper`, `heltec_tracker` | `heltec_v3` = ESP32-S3 + SX1262; `heltec_t114` = nRF52840; `heltec_v4` PA ~28 dBm |
| **RAK** | `rak4631` (`RAK_4631_repeater`, `_companion_radio_usb`, `_ble`, `_ethernet`, `_room_server`, `_sensor`), `rak11310`, `rak3112` | `rak4631` = nRF52840 + SX1262 |
| **LilyGo** | `lilygo_tbeam_SX1262`/`SX1276`/`_1w`, `lilygo_tdeck` (`LilyGo_TDeck_*`), `lilygo_t3s3`, `lilygo_techo`, `lilygo_tlora_c6` | Check `variants/<board>/platformio.ini` for exact env names |
| **Station** | `station_g2`, `station_g3_esp32` | `station_g2`: `MAX_LORA_TX_POWER=19`, `SX126X_RX_BOOSTED_GAIN=0` default |
| **Seeed / RPi** | `t1000-e`, `wio-tracker-l1`/`-1w`, `wio-e5-mini`, `xiao_nrf52`/`s3`, `rpi_picow`, `nano_g2_ultra`, `thinknode_m1..m9` | Inspect `variants/<board>/platformio.ini` |

## 3. Build, Test & Flash Commands

```bash
# Single target & native GoogleTest suite
pio run -e Heltec_v3_companion_radio_ble
pio run -t mergebin -e Heltec_v3_companion_radio_ble     # ESP32 .bin + -merged.bin
pio run -t create_uf2 -e RAK_4631_repeater              # nRF52 .uf2 + DFU .zip
pio test -e native -e native_kiss_modem -vv

# Batch builds via build.sh (clears out/ on each run)
sh build.sh list
export FIRMWARE_VERSION=v1.18.0 DISABLE_DEBUG=1
sh build.sh build-firmware RAK_4631_repeater
sh build.sh build-matching-firmwares Heltec_v3
```

- **ESP32**: `.bin` (app-only, preserves BLE pairing DB; flash at `0x10000` or via `start ota` AP `http://192.168.4.1/update`); `-merged.bin` (fresh flash at `0x00000` via `esptool.py -p /dev/ttyUSB0 --chip esp32-s3 write_flash 0x00000 <merged>.bin`).
- **nRF52**: Drag-and-drop `.uf2` in UF2 bootloader, or `adafruit-nrfutil --verbose dfu serial --package <file>.zip -p /dev/ttyACM0 -b 115200 --singlebank --touch 1200` (or `nRF DFU` BLE after `start ota`).
- **RP2040 / STM32**: RP2040 produces `.bin` + `.uf2` (`picotool`); STM32 produces `.bin` + `.hex`.

## 4. Coding, Memory & PR Conventions

- Open PRs against **`dev`**.
- **No dynamic heap allocation after `setup()` / `begin()`**.
- **Do not retroactively reformat existing files**; apply `.clang-format` (2-space indent, 110-char limit, `Attach` braces, sorted includes) only to modified/new code.
- Naming: `camelCase` functions/vars, `PascalCase` classes, `ALL_CAPS` `#define` constants. Keep `ENABLE_PRIVATE_KEY_EXPORT` disabled unless explicitly needed.
