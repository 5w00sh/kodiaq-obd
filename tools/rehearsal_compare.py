"""How verify_deploy.py compares V1's localStorage before and after an update or rollback.
Every key must be byte-identical, except the diagnostic log: each page load appends to it, so its old entries must instead
all survive (same time and message, same order). Only the oldest may be gone, and only because the 300-entry cap trimmed them."""
import json

LOG_KEY, LOG_CAP = "kobd_motionLog", 300

REPEAT_WINDOW = 5     # diagLog counts a repeat on the last entry, or on any of the last 5 for Motion lines

def _same_or_counted(o, n, counted_ok):
    """An old entry survives unchanged; only the last REPEAT_WINDOW old entries may gain a repeat count (n up, `last` set and never earlier than its previous `last`).
    ACCEPTED LIMIT (PENDING.md): 300 genuinely new appends that evict every old entry are rejected (indistinguishable from replacing the log): a conservative false fail."""
    if o == n:
        return True
    if not counted_ok:
        return False
    strip = lambda e: {k: v for k, v in e.items() if k not in ("n", "last")}
    return strip(o) == strip(n) and (n.get("n") or 1) > (o.get("n") or 1) and "last" in n and n["last"] >= (o.get("last") or o["t"])     # C1: `last` may only move forward from its own previous value; F6: and only together with a higher count (a repeat always counts up)

def log_kept(before, after, cap=LOG_CAP):
    """Every old entry survives in order and unchanged (full entries, so a same-timestamp edit is caught), except:
    - the last REPEAT_WINDOW old entries may gain a repeat count;
    - old entries may disappear only from the OLD end, and only when the cap requires it: then the new log is exactly `cap` long;
    - a log longer than the cap is never valid; what follows the old entries must be no older than the last old one."""
    try:
        old, new = (json.loads(s) for s in (before, after))
        old_k, new_k = [(e["t"], e["m"]) for e in old], [(e["t"], e["m"]) for e in new]
    except (TypeError, ValueError, KeyError):
        return False
    if not isinstance(old, list) or not isinstance(new, list) or len(new) > cap:
        return False
    for gone in range(len(old) + 1):
        keep = old[gone:]
        if old and not keep:                               # replacing the whole log is never a trim
            continue
        if len(new) < len(keep):
            continue
        if gone and len(new) != cap:                       # trimming is allowed only because the cap forced it
            continue
        if not all(_same_or_counted(o, new[i], gone + i >= len(old) - REPEAT_WINDOW) for i, o in enumerate(keep)):
            continue
        added = new[len(keep):]
        if keep and any(e["t"] < keep[-1]["t"] for e in added):   # what follows must be newer lines, not old ones moved or rewritten
            continue
        return True
    return False

def changed_keys(before, after):
    """Keys of `before` that `after` did not preserve."""
    return [k for k, v in before.items() if after.get(k) != v and not (k == LOG_KEY and log_kept(v, after.get(k)))]
