# HCalarm

Raspberry Pi motion alarm with a web dashboard and Telegram alerts.

![Dashboard](docs/dashboard.png)

## Features
- Arm/disarm from the dashboard or Telegram
- Repeating alerts while the alarm is active
- Superadmin, Admin and Member roles
- Event log with CSV export
- Simulation mode (no hardware needed)

## Architecture
```mermaid
flowchart LR
  PIR[PIR sensor] --> App[Flask app on Raspberry Pi]
  User[Browser] --> CF[Cloudflare Tunnel] --> App
  App <--> TG[Telegram Bot]
  App --> DB[(SQLite)]
```

## Hardware
Raspberry Pi 3 Model B and HC-SR501 PIR sensor.
VCC to pin 2, GND to pin 6, OUT to pin 11 (GPIO17).

## Quick start
1. `python -m venv venv` and activate it
2. `pip install -r requirements.txt` (on a Pi: `requirements-pi.txt`)
3. Copy `.env.example` to `.env` and fill it in
4. `python app.py`, open http://localhost:5000 and sign in as `admin`

## Security
Hashed passwords, CSRF protection, login rate limiting and security headers.
The server listens on localhost only.

## Limitations
A PIR sensor cannot tell people from pets. The system starts disarmed after a reboot.