"""Verify the stale-gate patch without importing the repo's heavy module graph.

Run from the patched worktree root:
    python3 stale_gate_verify.py

Expected: 17 PASS lines and "FAILURES: none".
Needs audit_trail/dashboard_generator.py (patched) and, for the payload section,
/home/eaguiar2015/stale-gate-push/repo/audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json (a copy of
audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json).
"""
import ast
import json
import sys

src = open('audit_trail/dashboard_generator.py', encoding='utf-8').read()
tree = ast.parse(src)
w = {}
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in ('_stamp_auto_expired', '_is_auto_expired_pick'):
        w[node.name] = ast.get_source_segment(src, node)
print('found', sorted(w))

pre = '_AUTO_EXPIRED_PATTERNS = {"stale","expired","auto","time_exit","max_hold","timed_out","timeout"}' + chr(10)
ns = {}
exec(pre + w['_is_auto_expired_pick'] + chr(10) + w['_stamp_auto_expired'], ns)
stamp = ns['_stamp_auto_expired']
is_auto = ns['_is_auto_expired_pick']


def gate(p):
    """_is_valid_resolved_pick's STALE rejection, inlined."""
    er = str(p.get('exit_reason', '') or '').upper().strip()
    return er.startswith('STALE') or er == 'INVALID_ENTRY'


fail = []


def ck(n, c):
    print(('PASS ' if c else 'FAIL ') + n)
    if not c:
        fail.append(n)


# A priced winner keeps a real reason, gains a countable status and a close date.
p = {'status': 'OPEN', 'pnl_pct': 6.2, 'exit_reason': 'TIME_EXIT', 'timestamp': '2026-05-25T10:00:00Z'}
stamp(p, 6226, '2026-12-03T00:00:00Z')
ck('winner WON', p['status'] == 'WON')
ck('keeps reason', p['exit_reason'] == 'TIME_EXIT')
ck('gets closed_at', p['closed_at'] == '2026-12-03T00:00:00Z')
ck('passes gate', not gate(p))
ck('still REAL', not is_auto(p))

# A priced loser, with no prior reason at all.
p = {'status': 'OPEN', 'pnl_pct': -3.1, 'exit_reason': '', 'timestamp': '2026-03-19T10:00:00Z'}
stamp(p, 4609, '2026-12-03T00:00:00Z')
ck('loser LOST', p['status'] == 'LOST')
ck('loser passes gate', not gate(p))

# A ghost row is untouched: still excluded, still marked.
p = {'status': 'OPEN', 'pnl_pct': 0, 'exit_reason': '', 'timestamp': '2026-01-01T10:00:00Z'}
stamp(p, 5037, '2026-12-03T00:00:00Z')
ck('ghost EXPIRED', p['status'] == 'EXPIRED')
ck('ghost STALE', p['exit_reason'].startswith('STALE (auto-expired >5037h)'))
ck('ghost no_pnl', p.get('expired_no_pnl') is True)
ck('ghost gated', gate(p))
ck('ghost auto', is_auto(p))

# Replay the real payload.
d = json.load(open('/home/eaguiar2015/stale-gate-push/repo/audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json'))
exp = [r for r in d['picks']['active_raw'] if str(r.get('status')) == 'EXPIRED']
priced = [dict(r) for r in exp if not is_auto(r)]
ghosts = [dict(r) for r in exp if is_auto(r)]
before = sum(1 for r in priced if not gate(r))
for r in priced:
    stamp(r, 6226, '2026-12-03T00:00:00Z')
after = sum(1 for r in priced if not gate(r))
wins = sum(1 for r in priced if r['status'] == 'WON')
losses = sum(1 for r in priced if r['status'] == 'LOST')
print('priced', len(priced), 'before', before, 'after', after)
print('WON', wins, 'LOST', losses, 'classified', wins + losses)
ck('all admitted', after == len(priced))
ck('all classified', wins + losses == len(priced))
ck('ghosts excluded', all(gate(r) for r in ghosts))

print('FAILURES:', fail if fail else 'none')
sys.exit(1 if fail else 0)
