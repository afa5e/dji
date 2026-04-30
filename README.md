# DJI RoboMaster S1 Controller

Direct plaintext-protocol control of the DJI RoboMaster S1. Pure Python — zero native dependencies. Based on the [official SDK protocol](https://github.com/dji-sdk/RoboMaster-SDK).

## Setup

No `pip install` needed. Just Python 3.6+.

### Connection Modes

| Mode | Flag | Default IP | Description |
|------|------|-----------|-------------|
| **AP** | `--conn ap` | 192.168.2.1 | Connect to robot's WiFi hotspot (default) |
| **STA** | `--conn sta` | auto-discover | Robot on same WiFi network |
| **RNDIS** | `--conn rndis` | 192.168.42.2 | USB wired connection |

## Usage

### Interactive REPL
```bash
python robomaster_control.py --conn ap
```

### Demo Sequence
```bash
python robomaster_control.py --conn ap --demo
```

### Specify IP Directly
```bash
python robomaster_control.py --conn sta --ip 192.168.1.100
```

### As a Library
```python
from robomaster_control import RoboMasterS1

with RoboMasterS1(conn_type="ap") as s1:
    s1.move(x=1.0, y=0, z=0)               # forward 1m
    s1.gimbal_moveto(pitch=10, yaw=30)      # aim gimbal
    s1.fire(times=3)                         # fire 3 rounds
    s1.set_leds(r=0, g=255, b=0)            # green LEDs
    s1.start_video()                         # H.264 stream
    s1.raw("chassis speed x 0.5 y 0 z 0")   # raw command
    print(f"Battery: {s1.get_battery()}%")
```

## REPL Commands

```
move <x> <y> <z>            Move (meters, meters, degrees)
drive <x> <y> <z>           Drive velocity (m/s, m/s, deg/s)
wheels <w1> <w2> <w3> <w4>  Direct wheel RPM
stop                         Stop movement
pos / att                    Query position / attitude

gimbal <pitch> <yaw>        Gimbal relative move
gimbalt <pitch> <yaw>       Gimbal absolute move
center                       Recenter gimbal
gsuspend / gresume           Suspend/resume gimbal

fire [n]                     Fire blaster n times
led <r> <g> <b> [comp] [fx]  Set LEDs (fx: solid/strobe/pulse/march)
led_off / led_breath / led_flash

mode <free|gimbal_lead|chassis_lead>
battery                      Battery percentage
video [on|off]               Toggle H.264 video stream
audio [on|off]               Toggle audio stream

armor_on / armor_off         Hit detection
ir_on / ir_off / ir <id>     IR distance sensors
raw <command>                Send raw plaintext command
quit                         Exit
```

## Protocol

Communicates via TCP on port 40923 using the RoboMaster plaintext SDK protocol. All commands are text strings terminated with `;`. Video streams on port 40921 (H.264), audio on 40922 (Opus).
