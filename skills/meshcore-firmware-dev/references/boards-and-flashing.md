# MeshCore Board Families, Build Platforms & Flashing Guide

Verified against MeshCore `platformio.ini`, `variants/`, `merge-bin.py`, `create-uf2.py`, and `arch/stm32/build_hex.py`.

---

## 1. PlatformIO Base Environments

| Base Env | MCU Family | Key Flags / Core | Artifact Scripts |
|---|---|---|---|
| `[arduino_base]` | Common | `RadioLib` pinned, `Crypto@^0.4.0`, `RTClib`, `CayenneLPP@1.6.1`, `115200` baud | — |
| `[esp32_base]` | ESP32 / S3 / C3 | `platformio/espressif32@6.11.0`, `-D ESP32_PLATFORM` | `merge-bin.py` |
| `[esp32c6_base]` | ESP32-C6 | `pioarduino` Arduino 3.x (`53.03.13-1`) | `merge-bin.py` |
| `[nrf52_base]` | nRF52840 | `nordicnrf52` + patched `Adafruit_nRF52_Arduino`, `-D NRF52_PLATFORM -D EXTRAFS=1 -D USE_CC310_HW_CRYPTO=1` | `create-uf2.py` |
| `[rp2040_base]` | RP2040 | `earlephilhower` core, `upload_protocol = picotool`, `-D RP2040_PLATFORM` | `.bin` + `.uf2` |
| `[stm32_base]` | STM32 / WLx | `ststm32@19.7.1`, `-D STM32_PLATFORM` | `arch/stm32/build_hex.py` |
| `[sensor_base]` | Sensor builds | `-D ENV_INCLUDE_GPS=1` + I2C drivers (BME/BMP280, BME680, AHTx0, SHT4x, INA219/226/3221, etc.) | — |

Default radio compile flags in `[arduino_base]`: `-D LORA_FREQ=869.618 -D LORA_BW=62.5 -D LORA_SF=8`.

---

## 2. Common Board Families & Representative Targets

| Family | Variant Directories / Representative `[env:...]` Names | Hardware Notes |
|---|---|---|
| **Heltec** | `heltec_v2`, `heltec_v3` (`Heltec_v3_*`, `Heltec_WSL3_*`), `heltec_v4` / `heltec_v4_r8`, `heltec_t114`, `heltec_wireless_paper`, `heltec_e213`, `heltec_e290`, `heltec_tracker` / `_v2`, `heltec_mesh_solar` | `heltec_v3` is ESP32-S3 + SX1262; `heltec_t114` is nRF52840; `heltec_v4` PA reaches ~28 dBm out |
| **RAK Wireless** | `rak4631` (`RAK_4631_repeater`, `_companion_radio_usb`, `_companion_radio_ble`, `_companion_radio_ethernet`, `_room_server`, `_sensor`, `_kiss_modem`), `rak11310`, `rak3112`, `rak3401`, `rak3x72`, `rak_wismesh_tag` | `rak4631` is nRF52840 + SX1262; optional RAK13800 Ethernet CLI on TCP port 23 |
| **LilyGo** | `lilygo_tbeam_SX1262`, `lilygo_tbeam_SX1276`, `lilygo_tbeam_supreme_SX1262`, `lilygo_tbeam_1w`, `lilygo_tdeck` (`LilyGo_TDeck_*`), `lilygo_t3s3`, `lilygo_techo` / `_card` / `_lite`, `lilygo_tlora_c6` | T-Deck supports companion UI, repeater, and KISS modem targets |
| **Station** | `station_g2`, `station_g3_esp32` | `station_g2`: ESP32-S3 + PA (`MAX_LORA_TX_POWER=19`, `SX126X_RX_BOOSTED_GAIN=0` default to prevent front-end overload) |
| **Seeed / RPi / Others** | `t1000-e`, `wio-tracker-l1`/`-1w`/`-eink`, `wio-e5-mini`/`-dev` (STM32WLx), `wio_wm1110`, `xiao_nrf52`/`s3`/`s3_wio`/`c3`/`c6`/`rp2040`, `rpi_picow` (`PicoW_*`), `nano_g2_ultra`, `thinknode_m1`..`m9`, `promicro` | Check `variants/<board>/platformio.ini` for exact env names |

---

## 3. Artifacts & Flashing Commands

### ESP32 (`ESP32_PLATFORM`)
- **`.bin` (app-only)**: Preserves flash filesystem and BLE pairing DB. Flash at `0x10000` or upload via `start ota` Wi-Fi AP (`MeshCore OTA` at `http://192.168.4.1/update`).
- **`-merged.bin` (full image)**: Includes bootloader & partition table for fresh devices. Flash at `0x00000`:
  ```bash
  esptool.py -p /dev/ttyUSB0 --chip esp32-s3 write_flash 0x00000 <firmware>-merged.bin
  ```

### nRF52840 (`NRF52_PLATFORM`)
- **`.uf2`**: Double-tap reset (or enter DFU) and copy `.uf2` onto the mounted USB mass-storage drive (`uf2conv.py -f 0xADA52840`).
- **`.zip` (DFU package)**: Flash over USB serial or BLE (`nRF DFU` after `start ota`):
  ```bash
  adafruit-nrfutil --verbose dfu serial --package <firmware>.zip -p /dev/ttyACM0 -b 115200 --singlebank --touch 1200
  ```
  (Note: `Adafruit_nRF52_Bootloader_OTAFIX` is recommended for reliable BLE/OTA updates.)

### RP2040 (`RP2040_PLATFORM`) & STM32 (`STM32_PLATFORM`)
- **RP2040**: Produces `.bin` and `.uf2` (`upload_protocol = picotool` or BOOTSEL `.uf2` copy).
- **STM32**: Produces `.bin` and `.hex` (via `arch/stm32/build_hex.py`).
