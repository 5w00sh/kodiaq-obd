#!/usr/bin/env python3
"""KODIAQ-SIM-ELM327: a SIMULATED ELM327 Bluetooth Classic (RFCOMM / Serial Port Profile) adapter for engineering tests (Tier B).  Evidence class: PIXEL+SIM-BT at best.
It is a test instrument, never a vehicle: the banner says SYNTHETIC, it needs no root, installs nothing, and changes NO adapter setting (it does not touch power,
discoverable or pairable). It registers an SPP profile with BlueZ over D-Bus for as long as it runs and unregisters on exit (also on Ctrl-C, SIGTERM, or after
--max-minutes). The vehicle/ELM behaviour comes from tests/sim/node_engine.cjs (same model as the browser simulator).
Run:   python3 tools/simbt/sim_elm327_bt.py            (see docs/SIMULATED_BLUETOOTH_ADAPTER.md for pairing and cleanup)
Self-checks (no phone needed):  --selftest-engine   --selftest-register
Control (type in this terminal while it runs): status | drop [error|hang|close] | ecu ok|silent|dead | ignition on|off | engine on|off | latency MS |
   fault PID kind [how]  (kinds: delay malformed nodata stale dead) | clear PID | play scenarios/x.json | help | quit"""
import os, sys, json, signal, subprocess, shutil, time, socket, argparse, pathlib
import dbus, dbus.service, dbus.mainloop.glib
from gi.repository import GLib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPP = "00001101-0000-1000-8000-00805f9b34fb"; NAME = "KODIAQ-SIM-ELM327"; PATH = "/kodiaq/simelm327"

def find_node():
    n = shutil.which("node")
    if n: return n
    try:
        import playwright; p = pathlib.Path(playwright.__file__).parent / "driver" / "node"
        if p.exists(): return str(p)
    except Exception: pass
    raise SystemExit("No Node runtime found (system node or the one bundled with Playwright)")

class Engine:
    def __init__(self):
        self.p = subprocess.Popen([find_node(), str(ROOT / "tests" / "sim" / "node_engine.cjs")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    def ask(self, o):
        self.p.stdin.write(json.dumps(o) + "\n"); self.p.stdin.flush(); return json.loads(self.p.stdout.readline())
    def close(self):
        try: self.p.stdin.close(); self.p.wait(timeout=3)
        except Exception: self.p.kill()

class Link:
    """One RFCOMM connection from the phone."""
    def __init__(self, fd, eng, log):
        self.sock = socket.socket(fileno=fd); self.sock.setblocking(False); self.eng = eng; self.log = log; self.buf = b""; self.hang = False; self.dead = False
        self.watch = GLib.io_add_watch(self.sock.fileno(), GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.on_io)
    def on_io(self, fd, cond):
        if cond & (GLib.IO_HUP | GLib.IO_ERR): self.close("peer closed"); return False
        try: data = self.sock.recv(4096)
        except BlockingIOError: return True
        except OSError: self.close("read error"); return False
        if not data: self.close("peer closed"); return False
        self.buf += data
        while b"\r" in self.buf:
            c, self.buf = self.buf.split(b"\r", 1); c = c.decode("ascii", "replace").strip()
            if c: self.answer(c)
        return True
    def answer(self, c):
        r = self.eng.ask({"cmd": c}); self.log(f"<- {c!r}")
        if r.get("silence") or self.hang: return
        text = (c + "\r" + "\r".join(r["lines"]) + "\r\r>").encode("ascii", "replace")
        GLib.timeout_add(int(r.get("delay", 15)), lambda: (self.send(text), False)[1])
    def send(self, b):
        if self.dead: return
        try: self.sock.send(b)
        except OSError: self.close("write error")
    def close(self, why="closed"):
        if self.dead: return
        self.dead = True; self.log(f"link closed ({why})")
        try: GLib.source_remove(self.watch)
        except Exception: pass
        try: self.sock.close()
        except Exception: pass

class Profile(dbus.service.Object):
    def __init__(self, bus, eng, log):
        super().__init__(bus, PATH); self.eng = eng; self.log = log; self.links = []
    @dbus.service.method("org.bluez.Profile1", in_signature="oha{sv}", out_signature="")
    def NewConnection(self, device, fd, props):
        n = fd.take(); self.log(f"phone connected ({str(device).split('/')[-1]})"); self.links.append(Link(n, self.eng, self.log))
    @dbus.service.method("org.bluez.Profile1", in_signature="o", out_signature="")
    def RequestDisconnection(self, device): self.log("disconnect requested"); self.drop("close")
    @dbus.service.method("org.bluez.Profile1", in_signature="", out_signature="")
    def Release(self): self.log("profile released by BlueZ")
    def drop(self, how="error"):
        for l in list(self.links):
            if how == "hang": l.hang = True
            else: l.close("injected drop (" + how + ")")
        if how != "hang": self.links = []

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--max-minutes", type=float, default=30); ap.add_argument("--channel", type=int, default=22)
    ap.add_argument("--selftest-engine", action="store_true"); ap.add_argument("--selftest-register", action="store_true")
    a = ap.parse_args()
    log = lambda m: print(time.strftime("%H:%M:%S ") + m, flush=True)
    eng = Engine()
    if a.selftest_engine:
        r = eng.ask({"cmd": "ATZ"}); assert "KODIAQ-SIM-ELM327" in r["lines"][0] and "SYNTHETIC" in r["lines"][0], r
        r = eng.ask({"cmd": "010C"}); assert r["lines"][0].startswith("410C"), r
        eng.ask({"op": {"op": "ecu", "mode": "dead"}}); assert eng.ask({"cmd": "010C"}).get("silence"), "dead ECU must be silent"
        eng.ask({"op": {"op": "ecu", "mode": "ok"}}); eng.ask({"op": {"op": "ignition", "on": False}}); assert eng.ask({"cmd": "0100"})["lines"] == ["UNABLE TO CONNECT"]
        print("engine self-test OK"); eng.close(); return
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True); bus = dbus.SystemBus()
    prof = Profile(bus, eng, log); mgr = dbus.Interface(bus.get_object("org.bluez", "/org/bluez"), "org.bluez.ProfileManager1")
    opts = {"Name": NAME, "Role": "server", "Channel": dbus.UInt16(a.channel), "RequireAuthentication": False, "RequireAuthorization": False, "AutoConnect": False}
    mgr.RegisterProfile(PATH, SPP, opts); log(f"registered SPP profile '{NAME}' on RFCOMM channel {a.channel} (runtime only; adapter settings untouched)")
    loop = GLib.MainLoop(); done = {"v": False}
    def shutdown(*_):
        if done["v"]: return
        done["v"] = True
        try: prof.drop("close")
        except Exception: pass
        try: mgr.UnregisterProfile(PATH); log("profile unregistered")
        except Exception as e: log("unregister: " + str(e))
        eng.close(); loop.quit()
    if a.selftest_register:
        GLib.timeout_add(3000, lambda: (log("self-test: registered and holding 3 s, now unregistering"), shutdown(), False)[2]); loop.run(); return
    for s in (signal.SIGINT, signal.SIGTERM): GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, s, lambda: (shutdown(), False)[1])
    GLib.timeout_add_seconds(int(a.max_minutes * 60), lambda: (log("max time reached"), shutdown(), False)[2])
    def on_stdin(fd, cond):
        line = sys.stdin.readline()
        if not line: shutdown(); return False
        w = line.split()
        try:
            if not w: return True
            if w[0] in ("quit", "exit"): shutdown(); return False
            if w[0] == "help": print(__doc__.split("Control")[1]); return True
            if w[0] == "status": print(eng.ask({"get": "state"}), "links:", len([l for l in prof.links if not l.dead])); return True
            if w[0] == "drop": prof.drop(w[1] if len(w) > 1 else "error"); return True
            if w[0] == "ecu": eng.ask({"op": {"op": "ecu", "mode": w[1]}})
            elif w[0] == "ignition": eng.ask({"op": {"op": "ignition", "on": w[1] == "on"}})
            elif w[0] == "engine": eng.ask({"op": {"op": "engine", "on": w[1] == "on"}})
            elif w[0] == "latency": eng.ask({"op": {"op": "latency", "ms": int(w[1])}})
            elif w[0] == "fault": eng.ask({"op": {"op": "fault", "pid": w[1], "spec": {"kind": w[2], **({"how": w[3]} if len(w) > 3 else {})}}})
            elif w[0] == "clear": eng.ask({"op": {"op": "clearFault", "pid": w[1]}})
            elif w[0] == "play":
                sc = json.loads(pathlib.Path(w[1]).read_text())
                for ev in sc.get("timeline", []):
                    if ev["op"] in ("tap", "reload", "announce"): continue            # browser-only steps
                    if ev["op"] in ("adapter", "drop") and not ev.get("up", False): GLib.timeout_add(int(ev["t"] * 1000), lambda ev=ev: (prof.drop(ev.get("how", "error")), False)[1])
                    elif ev["op"] == "adapter": continue                                 # the PC adapter itself is never powered off by this tool
                    else: GLib.timeout_add(int(ev["t"] * 1000), lambda ev=ev: (eng.ask({"op": ev}), False)[1])
                log("scenario scheduled: " + sc.get("name", w[1]))
            else: print("unknown command, type help")
            log("ok")
        except Exception as e: print("command failed:", e)
        return True
    GLib.io_add_watch(sys.stdin.fileno(), GLib.IO_IN, on_stdin)
    log(f"'{NAME}' is running (max {a.max_minutes:g} min). Type help. Ctrl-C stops and unregisters.")
    loop.run()
if __name__ == "__main__": main()
