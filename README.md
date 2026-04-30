# DJI RoboMaster S1 Controller

Python control interface for the DJI RoboMaster S1 using the [official SDK](https://github.com/dji-sdk/RoboMaster-SDK).

## Setup

```bash
pip install -r requirements.txt
```

### Connection Modes

| Mode | Flag | Description |
|------|------|-------------|
| **STA** | `--conn sta` | Robot on same WiFi network (default) |
| **AP** | `--conn ap` | Connect directly to robot's WiFi hotspot |
| **RNDIS** | `--conn rndis` | USB wired connection |

## Usage

### Interactive REPL
```bash
python robomaster_control.py --conn sta
```

### Demo Sequence
```bash
python robomaster_control.py --conn ap --demo
```

### As a Library
```python
from robomaster_control import RoboMasterS1

with RoboMasterS1(conn_type="sta") as s1:
    s1.move(x=1.0, y=0, z=0)           # forward 1m
    s1.gimbal_moveto(pitch=10, yaw=30)  # aim gimbal
    s1.fire(times=3)                     # fire 3 rounds
    s1.set_leds(r=0, g=255, b=0)        # green LEDs
    s1.start_video()                     # 720p stream
```

## REPL Commands

```
move <x> <y> <z>       Move (meters, meters, degrees)
drive <x> <y> <z>      Drive velocity (m/s, m/s, deg/s)
stop                    Stop movement
gimbal <pitch> <yaw>    Gimbal relative move
center                  Recenter gimbal
fire [n]                Fire blaster n times
fire_ir [n]             Fire infrared n times
led <r> <g> <b>         Set LED color
led_breath <r> <g> <b>  Breathing LEDs
led_flash <r> <g> <b>   Flashing LEDs
led_off                 LEDs off
video [on|off]          Toggle video stream
mode <free|gimbal_lead|chassis_lead>
info                    Print robot info
quit                    Exit
```
