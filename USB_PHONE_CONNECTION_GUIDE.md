# ROXI USB & Phone Connection Guide

## Overview
ROXI's laptop (Windows) acts as the primary processing brain, while the Android phone serves as the mobile interface for voice and text. This guide documents how to establish reliable communication between them.

## Recommended Connection: Wi-Fi (Preferred)

The most reliable approach works over your local Wi-Fi network — no USB cables required.

### Setup Steps

**1. Laptop: Start ROXI with WS server**
```bash
python main.py --serve websocket
```
or run both Telegram + WS:
```bash
python main.py --serve all
```

The WS+HTTP server runs at:
- Health:   `http://<LAPTOP_IP>:8765/health`
- WS:       `ws://<LAPTOP_IP>:8765/ws?token=<WS_AUTH_TOKEN>`

**2. Find laptop's IP**
- Windows: `ipconfig` → look for IPv4 Address under Wi-Fi/Ethernet
- Or: `hostname -I` in PowerShell/CMD

**3. Phone: Connect to laptop's Wi-Fi**
- Option A: Connect to your shared router/access point
- Option B: Laptop creates hotspot (see "USB Tethering" section below)

**4. Phone: Connect via WS client**
Any WebSocket client (or use the ROXI phone interface) connects to:
```
ws://<LAPTOP_IP>:8765/ws?token=<WS_AUTH_TOKEN>
```

### WS Auth Token
Set `WS_AUTH_TOKEN` in `.env` (e.g., `WS_AUTH_TOKEN=roxi-phone-2026`). 
- If empty: no auth required (testing only)
- If set: send as `?token=` query param or `X-Auth-Token` header

### Message Protocol
- Send plain text → receive AI response (via Ollama/qwen3:4b)
- Send `/clear` → clear conversation context
- Any text starting with `/` → Telegram-style command path
- Errors return `{"type":"error","message":"..."}`

---

## Secondary: USB Tethering

Use USB cable when Wi-Fi is unavailable. This requires a USB Type-C cable and enables internet sharing + direct device communication.

### Prerequisites (once per phone)

**1. Enable USB Debugging** (Developer options):
- Settings → About phone → Tap "Build number" 7 times → Developer options enabled
- Settings → Developer options → USB debugging → On

**2. Install Platform Tools** (optional; if using ADB):
- Download `platform-tools` from developer.android.com
- `C:\platform-tools\adb devices` should list your device

### Setup Steps

**1. Connect phone to laptop** via USB Type-C cable.

**2. Enable USB tethering** on phone:
- Settings → Network & internet → Hotspot & tethering → USB tethering → On
- *Note: This gives the phone internet via the laptop, and places both on the same TCP subnet.*

**3. Find phone's USB network IP**:
- Windows: `ipconfig` → look for "Ethernet" or "Android USB" adapter → IPv4 address (e.g., 192.168.137.1)
- Or: Use `adb shell ip addr` → find `inet` on `usb0` or `rndis0`

**4. Find laptop's IP on same USB network**:
- From same `ipconfig` output → the USB/ethernet adapter IP (e.g., 192.168.137.50)

**5. Phone connects to laptop WS**:
```
ws://192.168.137.50:8765/ws?token=roxi-phone-2026
```

### USB Tethering Notes
- Works on normal Android phones — no root required
- Shares laptop's internet with the phone
- Provides a direct network link between the two devices
- Disconnect USB to stop — no need to "pair" or "forget"
- May require " Ethernet " permission prompt on first connect

---

## Tertiary: ADB Port Forwarding (Developer Use Only)

For advanced debugging when USB is the only option and Wi-Fi isn't available.

### Setup
1. Enable USB debugging on Android (as above)
2. Connect phone via USB cable
3. On laptop: `adb tcp:8765 tcp:8765` — forwards laptop port 8765 over ADB
4. On phone: `adb reverse --list` — shows forwarded ports
5. Phone connects to: `localhost:8765` (or `10.0.2.2:8765` inside Android emulator)

### Limitations
- Requires USB debugging to be enabled on phone
- Only works while USB is connected + ADB daemon is running
- Not suitable for production use (intended for development/testing)
- May not work on all Android versions/manufacturer skins

---

## Transport-Agnostic Design

The WS server is designed so the **same code works** regardless of transport:

| Transport | Connection string | Requirements |
|-----------|------------------|--------------|
| Wi-Fi | `ws://192.168.1.50:8765/ws` | Same local network |
| USB tethering | `ws://192.168.137.1:8765/ws` | USB cable + tethering enabled |
| ADB forwarding | `ws://localhost:8765/ws` | USB + USB debugging |

The phone (or any WS client) only needs to know the laptop's IP address and the port — the server doesn't care how the connection was established.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| "Cannot connect to WS" | • Verify laptop WS server is running (`python main.py --serve websocket`)
• Check that phone and laptop are on same network
• If USB: enable USB tethering, verify IP addresses with `ipconfig`
| Health endpoint returns 500 | • Ensure Ollama is running: `ollama serve`
• Check `OLLAMA_HOST` in `.env` (default: `http://localhost:11434`)
| Auth rejection (401) | • Set `WS_AUTH_TOKEN` in `.env` and send `?token=<value>`
• Or leave `WS_AUTH_TOKEN=""` for open testing |
| Lag / delayed responses | • Model inference on RTX 3050 4GB takes 5–15s depending on prompt length
• Consider smaller model: `ollama model pull qwen2.5:1.5b` |
| Phone drops connection | • Re-run `python main.py --serve websocket` to restart WS server
• Check that no firewall is blocking port 8765 |

---

## Security Notes

- **Do not expose the WS port to the public internet**. Bind to LAN IP only (default `127.0.0.1` or set `WS_HOST=0.0.0.0` for LAN only).
- **Keep `WS_AUTH_TOKEN` secret** — treat it like a password. Store in `.env` (git-ignored).
- **CORS is not used** — the WS endpoint only accepts connections from the same origin (localhost LAN IP).
- **No credentials are transmitted** over WS except the optional auth token.
- **Audio/data privacy**: All STT/TTS processing stays on the laptop (local Ollama). The phone only sends/receives text.

---

## Commands Summary

| Action | Command |
|--------|---------|
| Start WS server only | `python main.py --serve websocket` |
| Start Telegram + WS | `python main.py --serve all` |
| Check health | `curl http://<LAPTOP_IP>:8765/health` |
| Connect phone (WS) | `ws://<LAPTOP_IP>:8765/ws?token=<TOKEN>` |
| Restart WS server | Kill process, then `python main.py --serve websocket` |
| Stop all | Ctrl+C in the terminal |

---

## Future: Wi-Fi Direct / Hotspot Mode

If neither Wi-Fi nor USB is available, the laptop can create a Wi-Fi hotspot and the phone connects to it. This is the next enhancement after Phase 1:
- Laptop: `netsh wlan set hostednetwork mode=allow ssid=ROXI key=password`
- Phone: Connect to ROXI hotspot
- Laptop: `netsh wlan start hostednetwork`
- Then phone WS client connects to laptop's hotspot IP

This guide covers the immediate Phase 1 connectivity. Phases 2–3 will add voice pipeline (STT/TTS) on top of this same transport layer.