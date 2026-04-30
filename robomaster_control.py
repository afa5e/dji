"""
RoboMaster S1 Control Interface

Full control of DJI RoboMaster S1 via the official SDK.
Supports chassis movement, gimbal, blaster, LEDs, camera, and sensor streaming.

Usage:
    python robomaster_control.py [--conn ap|sta|rndis]
"""

import argparse
import time
import threading
import sys

from robomaster import robot, led, blaster, camera


class RoboMasterS1:
    """High-level controller for the RoboMaster S1."""

    def __init__(self, conn_type="sta"):
        self.ep = robot.Robot()
        self.conn_type = conn_type
        self._connected = False
        self._streaming = False

    def connect(self):
        """Connect to the RoboMaster S1."""
        print(f"[*] Connecting via {self.conn_type.upper()}...")
        self.ep.initialize(conn_type=self.conn_type)
        self._connected = True
        version = self.ep.get_version()
        sn = self.ep.get_sn()
        print(f"[+] Connected! FW: {version} | SN: {sn}")
        return self

    def disconnect(self):
        """Disconnect and clean up."""
        if self._streaming:
            self.stop_video()
        self.ep.close()
        self._connected = False
        print("[*] Disconnected.")

    # ── Chassis ──────────────────────────────────────────────

    def move(self, x=0, y=0, z=0, xy_speed=0.5, z_speed=45):
        """Move chassis. x/y in meters, z in degrees."""
        print(f"[>] Move x={x} y={y} z={z}")
        self.ep.chassis.move(x=x, y=y, z=z, xy_speed=xy_speed, z_speed=z_speed).wait_for_completed()

    def drive(self, x=0, y=0, z=0, timeout=1):
        """Drive at velocity. x/y in m/s, z in deg/s."""
        self.ep.chassis.drive_speed(x=x, y=y, z=z, timeout=timeout)

    def drive_wheels(self, w1=0, w2=0, w3=0, w4=0):
        """Direct wheel control. w1=RF, w2=LF, w3=LB, w4=RB."""
        self.ep.chassis.drive_wheels(w1=w1, w2=w2, w3=w3, w4=w4)

    def stop(self):
        """Stop all chassis movement."""
        self.ep.chassis.drive_speed(x=0, y=0, z=0)

    # ── Gimbal ───────────────────────────────────────────────

    def gimbal_move(self, pitch=0, yaw=0, pitch_speed=50, yaw_speed=100):
        """Move gimbal relative to current position."""
        self.ep.gimbal.move(pitch=pitch, yaw=yaw, pitch_speed=pitch_speed, yaw_speed=yaw_speed).wait_for_completed()

    def gimbal_moveto(self, pitch=0, yaw=0, pitch_speed=50, yaw_speed=100):
        """Move gimbal to absolute position."""
        self.ep.gimbal.moveto(pitch=pitch, yaw=yaw, pitch_speed=pitch_speed, yaw_speed=yaw_speed).wait_for_completed()

    def gimbal_recenter(self):
        """Return gimbal to center."""
        self.ep.gimbal.recenter().wait_for_completed()

    def gimbal_drive(self, pitch_speed=0, yaw_speed=0):
        """Continuous gimbal speed control."""
        self.ep.gimbal.drive_speed(pitch_speed=pitch_speed, yaw_speed=yaw_speed)

    # ── Blaster ──────────────────────────────────────────────

    def fire(self, times=1, ir=False):
        """Fire blaster. Default water gel, ir=True for infrared."""
        fire_type = blaster.INFRARED_FIRE if ir else blaster.WATER_FIRE
        self.ep.blaster.fire(fire_type=fire_type, times=times)

    # ── LEDs ─────────────────────────────────────────────────

    def set_leds(self, r=0, g=0, b=0, comp=led.COMP_ALL, effect=led.EFFECT_ON, freq=5):
        """Set LED color/effect on specified armor components."""
        self.ep.led.set_led(comp=comp, r=r, g=g, b=b, effect=effect, freq=freq)

    def leds_off(self):
        """Turn off all LEDs."""
        self.ep.led.set_led(comp=led.COMP_ALL, r=0, g=0, b=0, effect=led.EFFECT_OFF)

    def leds_breath(self, r=255, g=0, b=0):
        """Breathing LED effect."""
        self.ep.led.set_led(comp=led.COMP_ALL, r=r, g=g, b=b, effect=led.EFFECT_BREATH)

    def leds_flash(self, r=255, g=255, b=0, freq=5):
        """Flashing LED effect."""
        self.ep.led.set_led(comp=led.COMP_ALL, r=r, g=g, b=b, effect=led.EFFECT_FLASH, freq=freq)

    # ── Camera ───────────────────────────────────────────────

    def start_video(self, display=True, resolution="720p"):
        """Start video stream."""
        res_map = {"360p": camera.STREAM_360P, "540p": camera.STREAM_540P, "720p": camera.STREAM_720P}
        self.ep.camera.start_video_stream(display=display, resolution=res_map.get(resolution, camera.STREAM_720P))
        self._streaming = True

    def stop_video(self):
        """Stop video stream."""
        self.ep.camera.stop_video_stream()
        self._streaming = False

    def read_frame(self):
        """Read latest camera frame as cv2 image."""
        return self.ep.camera.read_cv2_image(strategy="newest")

    # ── Sensors ──────────────────────────────────────────────

    def subscribe_position(self, callback, freq=5):
        self.ep.chassis.sub_position(freq=freq, callback=callback)

    def subscribe_attitude(self, callback, freq=5):
        self.ep.chassis.sub_attitude(freq=freq, callback=callback)

    def subscribe_gimbal_angle(self, callback, freq=5):
        self.ep.gimbal.sub_angle(freq=freq, callback=callback)

    def subscribe_battery(self, callback, freq=1):
        self.ep.battery.sub_battery_info(freq=freq, callback=callback)

    def subscribe_armor_hit(self, callback):
        self.ep.armor.sub_hit_event(callback=callback)

    def subscribe_distance(self, callback, freq=5):
        self.ep.sensor.sub_distance(freq=freq, callback=callback)

    def unsubscribe_all(self):
        """Unsubscribe from all sensor streams."""
        try:
            self.ep.chassis.unsub_position()
        except Exception:
            pass
        try:
            self.ep.chassis.unsub_attitude()
        except Exception:
            pass
        try:
            self.ep.gimbal.unsub_angle()
        except Exception:
            pass

    # ── Robot Mode ───────────────────────────────────────────

    def set_mode(self, mode="free"):
        """Set robot mode: free, gimbal_lead, chassis_lead."""
        mode_map = {
            "free": robot.FREE,
            "gimbal_lead": robot.GIMBAL_LEAD,
            "chassis_lead": robot.CHASSIS_LEAD,
        }
        self.ep.set_robot_mode(mode=mode_map.get(mode, robot.FREE))

    # ── Context Manager ──────────────────────────────────────

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()


# ── Interactive REPL ─────────────────────────────────────────

def repl(s1):
    """Simple interactive command loop."""
    HELP = """
Commands:
  move <x> <y> <z>       Move (meters, meters, degrees)
  drive <x> <y> <z>      Drive velocity (m/s, m/s, deg/s)
  stop                    Stop movement
  gimbal <pitch> <yaw>    Gimbal relative move
  center                  Recenter gimbal
  fire [n]                Fire blaster n times (default 1)
  fire_ir [n]             Fire infrared n times
  led <r> <g> <b>         Set LED color
  led_breath <r> <g> <b>  Breathing LEDs
  led_flash <r> <g> <b>   Flashing LEDs
  led_off                 LEDs off
  video [on|off]          Toggle video stream
  mode <free|gimbal_lead|chassis_lead>
  battery                 Print battery callback (subscribe)
  info                    Print robot info
  quit                    Exit
"""
    print(HELP)
    while True:
        try:
            line = input("s1> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue

        parts = line.split()
        cmd = parts[0].lower()
        args = parts[1:]

        try:
            if cmd == "move" and len(args) >= 3:
                s1.move(x=float(args[0]), y=float(args[1]), z=float(args[2]))
            elif cmd == "drive" and len(args) >= 3:
                s1.drive(x=float(args[0]), y=float(args[1]), z=float(args[2]))
            elif cmd == "stop":
                s1.stop()
            elif cmd == "gimbal" and len(args) >= 2:
                s1.gimbal_move(pitch=float(args[0]), yaw=float(args[1]))
            elif cmd == "center":
                s1.gimbal_recenter()
            elif cmd == "fire":
                n = int(args[0]) if args else 1
                s1.fire(times=n)
            elif cmd == "fire_ir":
                n = int(args[0]) if args else 1
                s1.fire(times=n, ir=True)
            elif cmd == "led" and len(args) >= 3:
                s1.set_leds(r=int(args[0]), g=int(args[1]), b=int(args[2]))
            elif cmd == "led_breath" and len(args) >= 3:
                s1.leds_breath(r=int(args[0]), g=int(args[1]), b=int(args[2]))
            elif cmd == "led_flash" and len(args) >= 3:
                s1.leds_flash(r=int(args[0]), g=int(args[1]), b=int(args[2]))
            elif cmd == "led_off":
                s1.leds_off()
            elif cmd == "video":
                if args and args[0] == "off":
                    s1.stop_video()
                    print("[*] Video stopped.")
                else:
                    s1.start_video()
                    print("[*] Video streaming.")
            elif cmd == "mode" and args:
                s1.set_mode(args[0])
                print(f"[*] Mode → {args[0]}")
            elif cmd == "info":
                print(f"FW: {s1.ep.get_version()} | SN: {s1.ep.get_sn()}")
            elif cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP)
            else:
                print(f"Unknown: {line}. Type 'help'.")
        except Exception as e:
            print(f"[!] Error: {e}")

    print("[*] Exiting REPL.")


def main():
    parser = argparse.ArgumentParser(description="RoboMaster S1 Controller")
    parser.add_argument("--conn", choices=["ap", "sta", "rndis"], default="sta",
                        help="Connection type (default: sta)")
    parser.add_argument("--demo", action="store_true",
                        help="Run a quick demo sequence instead of REPL")
    args = parser.parse_args()

    with RoboMasterS1(conn_type=args.conn) as s1:
        if args.demo:
            demo(s1)
        else:
            repl(s1)


def demo(s1):
    """Quick demo: LEDs → move → gimbal → fire."""
    print("[*] Running demo sequence...")

    # Flash LEDs red
    s1.set_leds(r=255, g=0, b=0, effect=led.EFFECT_FLASH)
    time.sleep(2)

    # Solid green
    s1.set_leds(r=0, g=255, b=0)
    time.sleep(1)

    # Move forward 0.5m
    s1.move(x=0.5)

    # Scan gimbal
    s1.gimbal_moveto(yaw=-45)
    s1.gimbal_moveto(yaw=45)
    s1.gimbal_recenter()

    # Fire
    s1.fire(times=3)

    # Breathing blue LEDs
    s1.leds_breath(r=0, g=0, b=255)
    time.sleep(3)

    # Move back
    s1.move(x=-0.5)

    s1.leds_off()
    print("[*] Demo complete.")


if __name__ == "__main__":
    main()
