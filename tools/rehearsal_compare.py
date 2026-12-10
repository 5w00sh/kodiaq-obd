"""How verify_deploy.py compares V1's localStorage before and after an update or rollback.
Every key must be byte-identical, except the diagnostic log: each page load appends to it, so its old entries must instead
all survive (same time and message, same order). Only the oldest may be gone, and only because the 300-entry cap trimmed them."""
import json

LOG_KEY, LOG_CAP = "kobd_motionLog", 300

def log_kept(before, after, cap=LOG_CAP):
    try:
        old, new = ([(e["t"], e["m"]) for e in json.loads(s)] for s in (before, after))
    except (TypeError, ValueError, KeyError):
        return False
    for gone in range(len(old) + 1):
        keep = old[gone:]
        added = new[len(keep):]
        if new[:len(keep)] != keep or (gone and len(new) != cap):
            continue
        if not old or all(t >= old[-1][0] for t, _ in added):     # what follows must be newer lines, not old ones moved or rewritten
            return True
    return False

def changed_keys(before, after):
    """Keys of `before` that `after` did not preserve."""
    return [k for k, v in before.items() if after.get(k) != v and not (k == LOG_KEY and log_kept(v, after.get(k)))]
