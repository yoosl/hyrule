"""Read-only world level estimates from one progress.sav snapshot."""
import json
import sys
from itertools import groupby
from pathlib import Path

# In a one-file build the Python module lives at the archive root, while
# PyInstaller places the bundled web data under src/web.
_SRC = Path(sys._MEIPASS) / 'src' if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
_RULES = json.loads((_SRC / 'web/world-level.json').read_bytes())
ACTORS = _RULES['actors']
COUNTERS = frozenset(k for actor in ACTORS for k in actor[-1])
LADDERS = {kind: [(gate, [row[2:] for row in group])
                  for gate, group in groupby((r for r in _RULES['events'] if r[1] == kind), key=lambda r: r[0])]
           for kind in ('enemy', 'gear', 'horn')}
LAST_GATE = max(ladder[-1][0] for ladder in LADDERS.values())


def milestones(score):
    """The first outstanding tier per category, with ties. Never cap the actual score."""
    result = []
    for kind, ladder in LADDERS.items():
        gate, entries = next((step for step in ladder if step[0] > score), ladder[-1])
        result.append(dict(kind=kind, gate=gate, remaining=max(0, gate - score), entries=entries))
    return sorted(result, key=lambda item: (item['remaining'] == 0, item['gate']))


def calculate(values):
    # Negative Int values and ambiguous duplicate fields aren't genuine zeroes.
    if any(v is None or not 0 <= v <= 0x7fffffff for v in values.values()):
        return dict(state='invalid')
    if len(values) != len(COUNTERS) or not COUNTERS.issubset(values):
        return dict(state='incomplete', read=len(COUNTERS.intersection(values)), expected=len(COUNTERS))
    rows = []
    base = bonus = 0
    for actor, points, cap, boss, once, keys in ACTORS:
        kills, guard, dodge, head, clean = (values[k] for k in keys)
        earned = min(kills, cap) * points
        # A fight may contain several skill events. Apply the limit per enemy
        # type, after weighting all four events. Keep half points intact.
        skills = (guard, dodge, head, clean)
        raw = (2 * (guard + dodge) + head + clean) * points / (20 if boss else 2)
        credit = min(earned, raw)
        base += earned
        bonus += credit
        rows.append(dict(id=actor, kills=kills, cap=cap, points=points, boss=boss, once=once,
                         skills=skills, base=earned, bonus=credit, raw=raw))
    total = base + bonus
    return dict(state='ready', base=base, bonus=bonus, total=total, limit=LAST_GATE,
                rows=rows, milestones=milestones(total))


def valid_options(value):
    if type(value) is not dict or set(value) != {'show', 'position'} or type(value['show']) is not bool:
        return False
    pos = value['position']
    return pos is None or (type(pos) is list and len(pos) == 2 and
                           all(type(n) is int and 0 <= n <= 65535 for n in pos))
