# MeshCore Firmware Engineering Rules

Drop-in `AGENTS.md` template for MeshCore C++ / PlatformIO firmware forks and hardware variant development.

## Architecture & Build Rules

- **Verify with native unit tests**: Run `pio test -e native -e native_kiss_modem -vv` after editing core packet, routing, table, serializer, UTF-8, or KISS modem code.
- **Check exact PlatformIO environments**: Inspect `variants/<board>/platformio.ini` before building with `pio run -e <env>`, `pio run -t mergebin -e <env>` (ESP32), or `pio run -t create_uf2 -e <env>` (nRF52).
- **Target `dev` for upstream PRs**: MeshCore upstream PRs target the `dev` branch.

## Embedded C++ Constraints

- **No dynamic heap allocation after `setup()` / `begin()`**: Use fixed buffers (`MAX_PACKET_PAYLOAD = 184`, `MAX_PATH_SIZE = 64`, `MAX_TRANS_UNIT = 255`) and static/member storage.
- **Respect `.clang-format` without mass-reformatting**: Format only new or modified code (2-space indent, 110-column limit, `Attach` braces, sorted includes). Do not retroactively reformat untouched files.
- **Preserve key-export security**: Keep `ENABLE_PRIVATE_KEY_EXPORT` disabled in production firmware builds unless explicitly required.
- **Respect protocol constants**: Maintain `PAYLOAD_VER_1` (`0x00`), packed `path_len` validation (`hash_size` 1–3, mode 3 invalid, `byte_len <= 64`), and little-endian wire integers.
