"""v6.7.5b: the privacy audit's detectors for Bluetooth addresses, personal device names, hostnames and private paths (positive and negative cases).
Samples are assembled at run time so this file never contains a literal that the audit itself would flag."""
import importlib.util, pathlib
import types
src_path = pathlib.Path(__file__).resolve().parent.parent / "tools" / "privacy_audit.py"
src = src_path.read_text().split("fails = []")[0]            # the detector table only: importing the whole file would run the audit
pa = types.SimpleNamespace(); ns = {"__file__": str(src_path)}; exec(compile(src, str(src_path), "exec"), ns); pa.RULES = ns["RULES"]
bad = 0
def check(c, m):
    global bad
    print(("PASS " if c else "FAIL ") + m); bad += (not c)
def hits(line): return {n for n, rx in pa.RULES.items() if rx.search(line)}
mac = ":".join(["DC", "A6", "32", "01", "02", "03"]); mac2 = "-".join(["dc", "a6", "32", "01", "02", "03"])
check("bluetooth-address" in hits("paired " + mac), "a colon-separated Bluetooth address is detected")
check("bluetooth-address" in hits("addr=" + mac2), "a dash-separated address is detected")
check("bluetooth-address" not in hits("time 12:34:56 and 10:20:30"), "clock times are not addresses")
check("bluetooth-address" not in hits("sha " + "ab" * 32), "hashes are not addresses")
check("personal-device-name" in hits("Alex" + "’s Pixel paired"), "a possessive device name is detected")
check("personal-device-name" in hits("Sam's " + "laptop"), "another possessive device name is detected")
check("personal-device-name" not in hits("the Pixel 10 Pro XL and a Vgate iCar2"), "generic product names are allowed")
check("local-hostname" in hits("ssh " + "desk-pc" + ".local"), "a .local hostname is detected")
check("local-hostname" in hits("host " + "nas" + ".home.arpa"), "a home.arpa hostname is detected")
check("local-hostname" not in hits("localhost and 127.0.0.1"), "localhost is allowed")
check("private-path" in hits("/var/home/" + "someone/x"), "an atomic-desktop home path is detected")
check("local-hostname" not in hits("seed setup" + ".local (e.g. a key)"), "the scenario field setup.local is not a host")
check("private-path" in hits("/media/" + "someone/usb/x"), "a removable-media path is detected")
check("home-path" in hits("/home/" + "someone/project"), "a home directory is detected")
check("private-path" not in hits("tests/out/run-1/shot.png"), "repository-relative paths are allowed")
raise SystemExit(1 if bad else 0)
