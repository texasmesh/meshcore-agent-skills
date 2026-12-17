Load the `meshcore-firmware-dev` skill before making changes.

Help me add/configure a MeshCore firmware target for `<board-name>` (`<MCU: ESP32-S3 | nRF52840 | RP2040 | STM32>`, radio `<SX1262 | SX1276 | LR1110>`).

Requirements:
1. Base the new variant in `variants/<board_slug>/` on the closest existing variant, wiring pin definitions, TX power limits, and PlatformIO base environment (`esp32_base`, `nrf52_base`, `rp2040_base`, or `stm32_base`).
2. Follow `.clang-format` (2-space indent, 110 cols, `Attach` braces) on modified/new lines only — do not reformat unrelated files.
3. Avoid dynamic heap allocation after `setup()` / `begin()`.
4. Build the new environment with `pio run -e <env>` and run `pio test -e native -e native_kiss_modem -vv` to verify no regressions.
