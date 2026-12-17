Load the `meshcore-python-cli` and `meshcore-protocol` skills before editing.

Build a Python 3.11+ async MeshCore bot named `<bot-name>` that connects over `<TCP host:port | serial port | BLE>` and monitors channel `<#channel-name>`.

Requirements:
1. Provision `<#channel-name>` additively (`SHA256("#name")[:16]`) without modifying or falling back to slot `0` (`Public`).
2. Strip leading `@[Bot]` and `Sender: ` prefixes before parsing commands (`<commands>`).
3. Format mentions as `@[SenderName]`, support emojis in sender names, and clamp/word-split all outbound messages to `<= 135` UTF-8 bytes.
4. Use a per-sender `time.monotonic()` rate limiter initialized to `None` (cooldown `<seconds>`s) and serialize `mc.commands.*` calls with `asyncio.Lock`.
5. Add unit tests covering message clamping, prefix sanitization, channel key derivation, and cooldown behavior, then run them.
