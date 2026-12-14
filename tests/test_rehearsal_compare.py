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

# ---- Codex's boundary cases (diag.3 review) ----
d = lambda e, **kw: {**e, **kw}
# 1. same-timestamp edit: the entry keeps its time but its text or another field changes
check(bad(with_log(old[:3] + [d(old[3], x="edited")] + old[4:])) == [LOG_KEY], "same-timestamp edit of an extra field in a middle entry fails")
check(bad(with_log(old[:2] + [d(old[2], n=9, last=old[2]["t"])] + old[3:])) == [], "a repeat count on an entry inside the last-5 window passes (Motion lines)")
check(bad(with_log(old[:-1] + [d(old[-1], m="rewritten")])) == [LOG_KEY], "rewritten text of the last entry (same time) fails")
check(bad(with_log(old[:-1] + [d(old[-1], n=3, last="2026-01-01T00:02:00.000Z")])) == [], "a repeat count on the last entry passes")
check(bad(with_log(old[:-1] + [d(old[-1], n=1, last="2026-01-01T00:02:00.000Z")], )) == [LOG_KEY], "a count of 1 with a last time is rejected (F6: diagLog() always counts a repeat up to 2 or more; was accepted before fix-up 3)")
far = [line(i) for i in range(20)]
check(bad({LOG_KEY: log(far[:3] + [d(far[3], n=4, last=far[3]["t"])] + far[4:])}, {LOG_KEY: log(far)}) == [LOG_KEY], "a repeat count on an old entry outside the repeat window fails")
check(bad({LOG_KEY: log(far[:-1] + [d(far[-1], n=2, last=far[-1]["t"]), line(40)])}, {LOG_KEY: log(far)}) == [], "count on the last entry plus an appended line passes")
check(bad({LOG_KEY: log(far[:-1] + [d(far[-1], n=5, last=far[-1]["t"])])}, {LOG_KEY: log(far[:-1] + [d(far[-1], n=6, last=far[-1]["t"])])}) == [LOG_KEY], "a repeat count that goes DOWN fails")
# 2. full log: a middle entry edited while the oldest is trimmed (cap boundary)
check(bad({LOG_KEY: log(full[1:150] + [d(full[150], m="edited")] + full[151:] + [line(300)])}, at_cap) == [LOG_KEY], "full log: middle edit together with a legitimate trim fails")
# 3. a 301-entry log (the cap was not applied)
check(bad({LOG_KEY: log(full + [line(300)])}, at_cap) == [LOG_KEY], "a 301-entry log fails")
check(bad({LOG_KEY: log(full[1:] + [line(300)])}, at_cap) == [], "full log: oldest trimmed, one appended passes")
check(bad({LOG_KEY: log(full[2:] + [line(300)])}, at_cap) == [LOG_KEY], "full log: two trimmed but only one appended (log below the cap) fails")
near = full[:299]
check(bad({LOG_KEY: log(near + [line(300), line(301)])}, {LOG_KEY: log(near)}) == [LOG_KEY], "299 history + 2 appended without trimming (301 entries) fails")
check(bad({LOG_KEY: log(near + [line(300)])}, {LOG_KEY: log(near)}) == [], "299 history + 1 appended (exactly the cap, nothing trimmed) passes")
check(bad({LOG_KEY: log(near[1:] + [line(300), line(301)])}, {LOG_KEY: log(near)}) == [], "seeded cap-boundary history (299): two appended, one oldest trimmed to hit the cap passes")
check(bad({LOG_KEY: log(near[2:] + [line(300), line(301)])}, {LOG_KEY: log(near)}) == [LOG_KEY], "299 history: trimming more than the cap needs fails")
check(bad({LOG_KEY: log(near[1:] + [line(300)])}, {LOG_KEY: log(near)}) == [LOG_KEY], "299 history: oldest dropped although the log is below the cap fails")
# C1 (fix-up 2): a repeat's `last` may only move FORWARD from the entry's own previous `last` (not merely past its first time)
rep = [line(i) for i in range(5)] + [line(5, n=3, last="2026-01-01T00:05:00.000Z")]
check(bad(with_log([*rep[:-1], d(rep[-1], n=4, last="2026-01-01T00:06:00.000Z")]), with_log(rep)) == [], "C1: a repeat whose last time moves forward passes")
check(bad(with_log([*rep[:-1], d(rep[-1], n=3, last="2026-01-01T00:05:00.000Z")]), with_log(rep)) == [], "C1: an unchanged repeated entry passes")
check(bad(with_log([*rep[:-1], d(rep[-1], n=3, last="2026-01-01T00:00:10.000Z")]), with_log(rep)) == [LOG_KEY], "C1: a repeat whose last time moves BACKWARDS (count unchanged) fails")
check(bad(with_log([*rep[:-1], d(rep[-1], n=4, last="2026-01-01T00:04:00.000Z")]), with_log(rep)) == [LOG_KEY], "C1: a count increase with an earlier last time fails")
# ACCEPTED LIMIT (PENDING.md): 300 genuinely new appends that evict every old entry look like a replaced log and are rejected (a conservative false fail)
check(bad({LOG_KEY: log([line(1000 + i) for i in range(300)])}, at_cap) == [LOG_KEY], "ACCEPTED LIMIT: 300 legitimate new appends that evict all old entries are (conservatively) rejected")

# F6 (fix-up 3): a repeat whose `last` moves FORWARD without the count going up is not a repeat (production diagLog() always increments n)
rep = {"t": "2026-01-01T00:00:05.000Z", "m": "Page: now hidden", "n": 4, "last": "2026-01-01T00:00:08.000Z"}
fwd = {**rep, "last": "2026-01-01T00:00:09.000Z"}
check(bad({LOG_KEY: log([fwd])}, {LOG_KEY: log([rep])}) == [LOG_KEY], "F6: `last` moved forward at an unchanged count is rejected")
check(bad({LOG_KEY: log([{**rep, "n": 5, "last": "2026-01-01T00:00:09.000Z"}])}, {LOG_KEY: log([rep])}) == [], "F6 control: `last` forward WITH the count up passes")
print("ALL OK")
