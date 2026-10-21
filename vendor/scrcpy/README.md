# scrcpy server, for fast TV keys

`scrcpy-server-v5.0.1` is the server half of scrcpy
(https://github.com/Genymobile/scrcpy), taken unchanged from the official
v5.0.1 release on 2026-10-21. scrcpy is Apache 2.0.

SHA-256, as the release's `SHA256SUMS.txt` lists it:

```
764eb6f79811d5211fe9df341120882ba9994c7a61b897d7bf3fb662e53bc536  scrcpy-server-v5.0.1
```

`homectl/keysend.py` copies it to each Fire TV and starts it with no picture
and no sound, so the TV keeps one program running that takes keys. A key
then lands in milliseconds, not the second or more that `input keyevent`
spends starting a program each time.

To change the version, put the new file here, change `VERSION` in
`homectl/keysend.py`, and check the key message in the release's
`ControlMessageReader.java`: the server refuses a client of another version.
