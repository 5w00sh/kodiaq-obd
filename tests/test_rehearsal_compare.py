"""The upgrade rehearsal's comparison (tools/rehearsal_compare.py): the diagnostic log may only grow or be trimmed at its old end; every other key is byte-identical."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
from rehearsal_compare import changed_keys, LOG_KEY, LOG_CAP

def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok: sys.exit(1)

line = lambda i, **kw: {"t": f"2026-01-01T00:{i // 60:02d}:{i % 60:02d}.000Z", "m": f"line {i}", **kw}
log = lambda entries: json.dumps(entries)
old = [line(i) for i in range(6)]
full = [line(i) for i in range(LOG_CAP)]
base = {LOG_KEY: log(old), "kobd_price": "1.459", "kobd_cal": "1.043"}
bad = lambda after, before=base: changed_keys(before, after)
with_log = lambda entries: {**base, LOG_KEY: log(entries)}
at_cap = {LOG_KEY: log(full)}

check(bad(dict(base)) == [], "unchanged data passes")
check(bad(with_log(old + [line(6), line(7)])) == [], "appended lines pass")
check(bad(with_log(old[:-1] + [line(5, n=3, last="2026-01-01T00:01:00.000Z"), line(60)])) == [], "a repeat count added to an old entry passes")
check(bad({LOG_KEY: log(full[2:] + [line(300), line(301)])}, at_cap) == [], "oldest entries trimmed by the cap pass")
check(bad(with_log(old[:3] + [{**old[3], "m": "edited"}] + old[4:] + [line(6)])) == [LOG_KEY], "edited middle entry fails")
check(bad(with_log(old[:3] + [{**old[3], "t": line(30)["t"]}] + old[4:])) == [LOG_KEY], "changed time of a middle entry fails")
check(bad(with_log(old[:3] + old[4:] + [line(6)])) == [LOG_KEY], "deleted middle entry fails")
check(bad({LOG_KEY: log(full[:150] + [{**full[150], "m": "edited"}] + full[151:])}, at_cap) == [LOG_KEY], "edited middle entry in a full log fails")
check(bad({LOG_KEY: log(full[:150] + full[151:] + [line(300)])}, at_cap) == [LOG_KEY], "deleted middle entry in a full log fails")
check(bad(with_log(old[1:] + [line(6)])) == [LOG_KEY], "oldest entry dropped below the cap fails")
check(bad(with_log([old[1], old[0]] + old[2:])) == [LOG_KEY], "reordered entries fail")
check(bad(with_log([])) == [LOG_KEY], "emptied log fails")
check(bad({**base, LOG_KEY: "not json"}) == [LOG_KEY], "unreadable log fails")
check(bad({k: v for k, v in base.items() if k != LOG_KEY}) == [LOG_KEY], "missing log fails")
check(bad({**base, "kobd_price": "1.460"}) == ["kobd_price"], "changed non-log key fails")
check(bad({**base, "kobd_cal": "1.043 "}) == ["kobd_cal"], "a single extra byte in a non-log key fails")
check(bad({k: v for k, v in base.items() if k != "kobd_cal"}) == ["kobd_cal"], "missing non-log key fails")
check(bad({**base, "kobd_cal": log(old + [line(6)])}, {**base, "kobd_cal": log(old)}) == ["kobd_cal"], "append-only is allowed for the log key only")
