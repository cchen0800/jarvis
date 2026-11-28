# Jarvis (`homectl`)

A local-first bedroom room-agent running on a Mac Mini. It listens for a wake word from a phone mic, transcribes speech locally, reasons with Claude, speaks responses through the TV, plays music on a HomePod, controls Govee lights, drives a Fire TV over ADB, and renders a live 8-bit stage onto the TV screen.

## Architecture

- **Brain & server (`brain.py`, `server.py`, `homectl/`):** FastAPI/WebSocket control plane, Claude tool-use loop, permission guardrails (`homectl/permissions.py`), and device integrations (Govee, ADB, Spotify/HomePod).
- **Audio & wake word (`ears.py`, `miclink.py`):** Local wake-word detection and speech-to-text streaming from a paired phone or room mic.
- **TV stage & remotes (`tvos/`, `web/`, `JarvisRemote/`):** Browser-rendered TV stage plus a native Swift/iOS remote app (`JarvisRemote`) and macOS media-key helper (`JarvisKeys`).
- **Camera & guard (`guard.py`, `go2rtc.yaml`):** Local camera capture piped over loopback RTSP to `go2rtc` for WebRTC streaming.
- **Reliability & QA (`watchdog.py`, `qa.py`, `tests/`):** Process watchdog, automated test suite, and deployment hooks (`launchd/`, `tools/`).

## Security model

- **LAN / Wi-Fi:** Control pages and APIs require a shared `HOMECTL_TOKEN` (by header or query param); empty tokens are restricted to loopback (`127.0.0.1`) only.
- **Remote access:** Media/WebRTC streams stay on private Tailscale; the web remote sits behind a reverse proxy with Google OAuth (`oauth2-proxy`) and an explicit allow-list, without trusting forwarded `127.0.0.1` headers without an authenticated identity.
- **Agent boundaries:** `homectl/permissions.py` enforces explicit allow/deny rules on what the model can invoke autonomously.
