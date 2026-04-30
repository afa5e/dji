"""
RoboMaster S1 Control Interface

Direct plaintext protocol control over TCP — zero native dependencies.
Supports chassis, gimbal, blaster, LEDs, armor, sensors, video, audio.

Connection modes:
  AP    — connect to robot's WiFi hotspot (192.168.2.1)
  STA   — robot on same WiFi network (auto-discover or specify IP)
  RNDIS — USB wired (192.168.42.2)

Usage:
    python robomaster_control.py [--conn ap|sta|rndis] [--ip 192.168.x.x] [--demo]
"""

import argparse
import socket
import select
import threading
import queue
import time
import sys


# ── Default IPs per connection mode ──────────────────────────

CONN_IPS = {
    "ap": "192.168.2.1",
    "rndis": "192.168.42.2",
    "sta": None,  # auto-discover
}

CTRL_PORT = 40923
VIDEO_PORT = 40921
AUDIO_PORT = 40922
PUSH_PORT = 40924
EVENT_PORT = 40925
IP_PORT = 40926


class RoboMasterS1:
    """Direct plaintext-protocol controller for the RoboMaster S1."""

    def __init__(self, conn_type="ap", ip=None):
        self.conn_type = conn_type
        self.ip = ip or CONN_IPS.get(conn_type)
        self._ctrl_sock = None
        self._push_sock = None
        self._event_sock = None
        self._connected = False
        self._push_thread = None
        self._push_callbacks = {}
        self._push_running = False
        self._video_sock = None
        self._streaming = False

    # ── Connection ───────────────────────────────────────────

    def connect(self):
        if not self.ip and self.conn_type == "sta":
            self.ip = self._discover_ip()
        if not self.ip:
            raise ConnectionError("No robot IP. Use --ip or connect to robot WiFi.")

        print(f"[*] Connecting to {self.ip} via {self.conn_type.upper()}...")

        # Control socket (TCP)
        self._ctrl_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._ctrl_sock.settimeout(5)
        self._ctrl_sock.connect((self.ip, CTRL_PORT))

        # Event socket (TCP)
        self._event_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._event_sock.settimeout(5)
        self._event_sock.connect((self.ip, EVENT_PORT))

        # Push socket (UDP)
        self._push_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._push_sock.bind(("", PUSH_PORT))
        self._push_sock.settimeout(2)

        # Start push listener
        self._push_running = True
        self._push_thread = threading.Thread(target=self._push_listener, daemon=True)
        self._push_thread.start()

        # Enter SDK mode
        resp = self._cmd("command")
        if resp and "ok" not in resp.lower():
            print(f"[!] SDK mode response: {resp}")
        self._connected = True

        # Get version
        version = self._cmd("version ?")
        print(f"[+] Connected! FW: {version}")
        return self

    def disconnect(self):
        if self._streaming:
            self.stop_video()
        try:
            self._cmd("quit")
        except Exception:
            pass
        self._push_running = False
        self._connected = False
        for sock in [self._ctrl_sock, self._event_sock, self._push_sock, self._video_sock]:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass
        print("[*] Disconnected.")

    def _discover_ip(self, timeout=10):
        """Listen for robot IP broadcast on STA mode."""
        print("[*] Waiting for robot IP broadcast...")
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("", IP_PORT))
        sock.settimeout(timeout)
        try:
            msg, addr = sock.recvfrom(1024)
            text = msg.decode("utf-8")
            # Format: "robot ip X.X.X.X"
            if "robot ip" in text:
                ip = text[text.find("robot ip ") + 9:].strip()
                print(f"[+] Discovered robot at {ip}")
                return ip
        except socket.timeout:
            print("[!] No robot found on network.")
        finally:
            sock.close()
        return None

    # ── Command Protocol ─────────────────────────────────────

    def _cmd(self, command, timeout=5):
        """Send plaintext command, return response string."""
        msg = command if command.endswith(";") else command + ";"
        self._ctrl_sock.send(msg.encode("utf-8"))
        self._ctrl_sock.settimeout(timeout)
        try:
            data = self._ctrl_sock.recv(4096)
            return data.decode("utf-8").strip().rstrip(";")
        except socket.timeout:
            return None

    def _cmd_ok(self, command, timeout=5):
        """Send command, return True if response is 'ok'."""
        resp = self._cmd(command, timeout)
        return resp is not None and "ok" in resp.lower()

    # ── Push Data Listener ───────────────────────────────────

    def _push_listener(self):
        while self._push_running:
            try:
                ready, _, _ = select.select([self._push_sock, self._event_sock], [], [], 1)
                for sock in ready:
                    data, _ = sock.recvfrom(4096)
                    text = data.decode("utf-8").strip()
                    for prefix, cb in self._push_callbacks.items():
                        if text.startswith(prefix):
                            cb(text)
            except Exception:
                pass

    def on_push(self, prefix, callback):
        """Register callback for push data starting with prefix."""
        self._push_callbacks[prefix] = callback

    def off_push(self, prefix):
        self._push_callbacks.pop(prefix, None)

    # ── Chassis ──────────────────────────────────────────────

    def move(self, x=0, y=0, z=0, vxy=0.5, vz=45):
        """Move to relative position. x/y meters, z degrees. Blocks until done."""
        parts = []
        if x: parts.append(f"x {x}")
        if y: parts.append(f"y {y}")
        if z: parts.append(f"z {z}")
        if vxy: parts.append(f"vxy {vxy}")
        if vz: parts.append(f"vz {vz}")
        cmd = "chassis move " + " ".join(parts)
        print(f"[>] {cmd}")
        return self._cmd(cmd, timeout=30)

    def drive(self, x=0, y=0, z=0):
        """Drive at velocity. x/y m/s, z deg/s."""
        return self._cmd(f"chassis speed x {x} y {y} z {z}")

    def drive_wheels(self, w1=0, w2=0, w3=0, w4=0):
        """Direct wheel RPM. w1=RF, w2=LF, w3=RR, w4=LR."""
        return self._cmd(f"chassis wheel w1 {w1} w2 {w2} w3 {w3} w4 {w4}")

    def stop(self):
        """Stop chassis movement."""
        return self._cmd("chassis speed x 0 y 0 z 0")

    def get_position(self):
        """Query chassis position → (x, y, z)."""
        resp = self._cmd("chassis position ?")
        if resp:
            return tuple(float(v) for v in resp.split())
        return None

    def get_attitude(self):
        """Query chassis attitude → (pitch, roll, yaw)."""
        resp = self._cmd("chassis attitude ?")
        if resp:
            return tuple(float(v) for v in resp.split())
        return None

    def get_speed(self):
        """Query chassis speed → (x, y, z, w1, w2, w3, w4)."""
        resp = self._cmd("chassis speed ?")
        if resp:
            return tuple(float(v) for v in resp.split())
        return None

    def get_status(self):
        """Query chassis status flags."""
        return self._cmd("chassis status ?")

    def push_chassis(self, position=False, attitude=False, status=False, freq=5):
        """Enable chassis data push."""
        parts = []
        if position: parts.append(f"position on pfreq {freq}")
        if attitude: parts.append(f"attitude on afreq {freq}")
        if status: parts.append(f"status on sfreq {freq}")
        if parts:
            return self._cmd("chassis push " + " ".join(parts))

    # ── Gimbal ───────────────────────────────────────────────

    def gimbal_move(self, pitch=0, yaw=0, vp=50, vy=100):
        """Gimbal relative move. Blocks until done."""
        cmd = f"gimbal move p {pitch} y {yaw} vp {vp} vy {vy}"
        print(f"[>] {cmd}")
        return self._cmd(cmd, timeout=15)

    def gimbal_moveto(self, pitch=0, yaw=0, vp=50, vy=100):
        """Gimbal absolute move. Blocks until done."""
        cmd = f"gimbal moveto p {pitch} y {yaw} vp {vp} vy {vy}"
        print(f"[>] {cmd}")
        return self._cmd(cmd, timeout=15)

    def gimbal_drive(self, pitch_speed=0, yaw_speed=0):
        """Continuous gimbal speed control."""
        return self._cmd(f"gimbal speed p {pitch_speed} y {yaw_speed}")

    def gimbal_recenter(self):
        print("[>] gimbal recenter")
        return self._cmd("gimbal recenter", timeout=10)

    def gimbal_suspend(self):
        return self._cmd("gimbal suspend")

    def gimbal_resume(self):
        return self._cmd("gimbal resume")

    def get_gimbal_attitude(self):
        """Query gimbal attitude → (pitch, yaw)."""
        resp = self._cmd("gimbal attitude ?")
        if resp:
            return tuple(float(v) for v in resp.split())
        return None

    def push_gimbal(self, freq=5):
        """Enable gimbal attitude push."""
        return self._cmd(f"gimbal push attitude on afreq {freq}")

    # ── Blaster ──────────────────────────────────────────────

    def fire(self, times=1):
        """Fire water gel blaster."""
        self._cmd(f"blaster bead {times}")
        return self._cmd("blaster fire")

    # ── LEDs ─────────────────────────────────────────────────

    def set_leds(self, r=255, g=0, b=0, comp="all", effect="solid"):
        """Set LED color/effect.
        comp: all, chassis_front, chassis_rear, gimbal_left, gimbal_right
        effect: solid, strobe, pulse, march
        """
        return self._cmd(f"led control comp {comp} r {r} g {g} b {b} effect {effect}")

    def leds_off(self):
        return self.set_leds(r=0, g=0, b=0, effect="solid")

    def leds_breath(self, r=255, g=0, b=0):
        return self.set_leds(r=r, g=g, b=b, effect="pulse")

    def leds_flash(self, r=255, g=255, b=0):
        return self.set_leds(r=r, g=g, b=b, effect="strobe")

    # ── Armor ────────────────────────────────────────────────

    def armor_sensitivity(self, value=5):
        """Set armor hit sensitivity (1-10)."""
        return self._cmd(f"armor sensitivity {value}")

    def armor_hit_on(self):
        """Enable armor hit event reporting."""
        return self._cmd("armor event hit on")

    def armor_hit_off(self):
        return self._cmd("armor event hit off")

    # ── Robot ────────────────────────────────────────────────

    def set_mode(self, mode="free"):
        """Set robot mode: free, gimbal_lead, chassis_lead."""
        return self._cmd(f"robot mode {mode}")

    def get_mode(self):
        return self._cmd("robot mode ?")

    def get_battery(self):
        """Get battery percentage."""
        resp = self._cmd("robot battery ?")
        if resp:
            try:
                return int(resp)
            except ValueError:
                return resp
        return None

    # ── Video / Audio ────────────────────────────────────────

    def start_video(self):
        """Start H.264 video stream on port 40921."""
        resp = self._cmd("stream on")
        if resp and "ok" in resp.lower():
            self._video_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._video_sock.settimeout(5)
            self._video_sock.connect((self.ip, VIDEO_PORT))
            self._streaming = True
            print("[*] Video stream started (H.264 on :40921)")
        return resp

    def stop_video(self):
        self._streaming = False
        if self._video_sock:
            self._video_sock.close()
            self._video_sock = None
        return self._cmd("stream off")

    def read_video_data(self, size=4096):
        """Read raw H.264 video data from stream."""
        if self._video_sock:
            try:
                return self._video_sock.recv(size)
            except Exception:
                return None

    def start_audio(self):
        return self._cmd("audio on")

    def stop_audio(self):
        return self._cmd("audio off")

    # ── IR Distance Sensor ───────────────────────────────────

    def ir_on(self):
        return self._cmd("ir_distance_sensor measure on")

    def ir_off(self):
        return self._cmd("ir_distance_sensor measure off")

    def ir_distance(self, sensor_id=1):
        """Get IR distance in mm."""
        resp = self._cmd(f"ir_distance_sensor distance {sensor_id} ?")
        if resp:
            try:
                return int(resp)
            except ValueError:
                return resp
        return None

    # ── PWM ──────────────────────────────────────────────────

    def pwm_value(self, port, value):
        """Set PWM duty cycle (0-100) on port."""
        return self._cmd(f"pwm value {port} {value}")

    def pwm_freq(self, port, freq):
        """Set PWM frequency on port."""
        return self._cmd(f"pwm freq {port} {freq}")

    # ── Camera Settings ──────────────────────────────────────

    def camera_exposure(self, level="medium"):
        """Set camera exposure: small, medium, large."""
        return self._cmd(f"camera exposure {level}")

    # ── AI Vision ────────────────────────────────────────────

    def ai_push(self, attr, on=True):
        """Enable/disable AI push. attr: person, pose, gesture, line, marker, robot."""
        switch = "on" if on else "off"
        return self._cmd(f"AI push {attr} {switch}")

    # ── Sound Detection ──────────────────────────────────────

    def sound_applause(self, on=True):
        """Enable/disable applause detection."""
        switch = "on" if on else "off"
        return self._cmd(f"sound event applause {switch}")

    # ── Raw Command ──────────────────────────────────────────

    def raw(self, command):
        """Send arbitrary plaintext command."""
        return self._cmd(command)

    # ── Context Manager ──────────────────────────────────────

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()


# ── Interactive REPL ─────────────────────────────────────────

def repl(s1):
    HELP = """
Commands:
  move <x> <y> <z>       Move (meters, meters, degrees)
  drive <x> <y> <z>      Drive velocity (m/s, m/s, deg/s)
  wheels <w1> <w2> <w3> <w4>  Direct wheel RPM
  stop                    Stop movement
  pos                     Query position
  att                     Query attitude

  gimbal <pitch> <yaw>    Gimbal relative move
  gimbalt <pitch> <yaw>   Gimbal absolute move
  center                  Recenter gimbal
  gsuspend / gresume      Suspend/resume gimbal

  fire [n]                Fire blaster n times
  led <r> <g> <b> [comp] [effect]   Set LEDs
  led_off                 LEDs off
  led_breath <r> <g> <b>  Breathing LEDs
  led_flash <r> <g> <b>   Flashing LEDs

  mode <free|gimbal_lead|chassis_lead>
  battery                 Battery percentage
  video [on|off]          Toggle video stream
  audio [on|off]          Toggle audio stream

  armor_on / armor_off    Toggle hit detection
  ir_on / ir_off          Toggle IR sensors
  ir <id>                 Read IR distance

  raw <command>           Send raw plaintext command
  help                    Show this help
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
            elif cmd == "wheels" and len(args) >= 4:
                s1.drive_wheels(w1=int(args[0]), w2=int(args[1]), w3=int(args[2]), w4=int(args[3]))
            elif cmd == "stop":
                s1.stop()
                print("[*] Stopped.")
            elif cmd == "pos":
                print(f"Position: {s1.get_position()}")
            elif cmd == "att":
                print(f"Attitude: {s1.get_attitude()}")
            elif cmd == "gimbal" and len(args) >= 2:
                s1.gimbal_move(pitch=float(args[0]), yaw=float(args[1]))
            elif cmd == "gimbalt" and len(args) >= 2:
                s1.gimbal_moveto(pitch=float(args[0]), yaw=float(args[1]))
            elif cmd == "center":
                s1.gimbal_recenter()
            elif cmd == "gsuspend":
                s1.gimbal_suspend()
            elif cmd == "gresume":
                s1.gimbal_resume()
            elif cmd == "fire":
                n = int(args[0]) if args else 1
                s1.fire(times=n)
                print(f"[*] Fired {n}x")
            elif cmd == "led" and len(args) >= 3:
                comp = args[3] if len(args) > 3 else "all"
                effect = args[4] if len(args) > 4 else "solid"
                s1.set_leds(r=int(args[0]), g=int(args[1]), b=int(args[2]), comp=comp, effect=effect)
            elif cmd == "led_off":
                s1.leds_off()
            elif cmd == "led_breath" and len(args) >= 3:
                s1.leds_breath(r=int(args[0]), g=int(args[1]), b=int(args[2]))
            elif cmd == "led_flash" and len(args) >= 3:
                s1.leds_flash(r=int(args[0]), g=int(args[1]), b=int(args[2]))
            elif cmd == "mode" and args:
                resp = s1.set_mode(args[0])
                print(f"[*] Mode → {args[0]} ({resp})")
            elif cmd == "battery":
                print(f"Battery: {s1.get_battery()}%")
            elif cmd == "video":
                if args and args[0] == "off":
                    s1.stop_video()
                    print("[*] Video stopped.")
                else:
                    s1.start_video()
            elif cmd == "audio":
                if args and args[0] == "off":
                    s1.stop_audio()
                    print("[*] Audio stopped.")
                else:
                    s1.start_audio()
                    print("[*] Audio started.")
            elif cmd == "armor_on":
                s1.armor_hit_on()
                print("[*] Armor hit detection ON.")
            elif cmd == "armor_off":
                s1.armor_hit_off()
            elif cmd == "ir_on":
                s1.ir_on()
                print("[*] IR sensors ON.")
            elif cmd == "ir_off":
                s1.ir_off()
            elif cmd == "ir" and args:
                print(f"IR[{args[0]}]: {s1.ir_distance(int(args[0]))} mm")
            elif cmd == "raw" and args:
                resp = s1.raw(" ".join(args))
                print(f"[<] {resp}")
            elif cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP)
            else:
                print(f"Unknown: {line}. Type 'help'.")
        except Exception as e:
            print(f"[!] Error: {e}")

    print("[*] Exiting REPL.")


def demo(s1):
    """Quick demo: LEDs → move → gimbal scan → fire."""
    print("[*] Running demo sequence...")

    # Flash LEDs red
    s1.set_leds(r=255, g=0, b=0, effect="strobe")
    time.sleep(2)

    # Solid green
    s1.set_leds(r=0, g=255, b=0)
    time.sleep(1)

    # Move forward 0.5m
    s1.move(x=0.5)

    # Scan gimbal left/right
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

    # Battery check
    print(f"[*] Battery: {s1.get_battery()}%")
    print("[*] Demo complete.")


def main():
    parser = argparse.ArgumentParser(description="RoboMaster S1 Controller")
    parser.add_argument("--conn", choices=["ap", "sta", "rndis"], default="ap",
                        help="Connection type (default: ap)")
    parser.add_argument("--ip", default=None,
                        help="Robot IP (overrides auto-detection)")
    parser.add_argument("--demo", action="store_true",
                        help="Run a quick demo sequence instead of REPL")
    args = parser.parse_args()

    with RoboMasterS1(conn_type=args.conn, ip=args.ip) as s1:
        if args.demo:
            demo(s1)
        else:
            repl(s1)


if __name__ == "__main__":
    main()
