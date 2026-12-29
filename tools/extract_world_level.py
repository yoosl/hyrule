"""Refresh the compact offline level table from a local, unpacked game.
From the project root: python tools/extract_world_level.py GAME_DIRECTORY
No game files, names, illustrations or saved player data are copied.
"""
from pathlib import Path
from fractions import Fraction
import json
import sys

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ('DefeatedNumGameDataHash', 'GuardJustCountHash', 'JustAvoidCountHash',
          'HeadShotCountHash', 'DefeatedNoDamageCountHash')


def extract(data, weapons):
    actors = []
    for row in data['PointDefineList']:
        e = row['LevelSensorGameDataElement']
        actor = e['ActorName']
        once = (actor in ('Enemy_MiddleBoss_Goron', 'Enemy_LikeLike_Tar') or
                actor.startswith('Enemy_DungeonBoss_') and not actor.endswith('_Underground'))
        assert row['Point'].is_integer()
        actors.append([actor, int(row['Point']), row.get('MaxNum', 10),
                       row.get('IsEnableBossPlayerSkillRate', False), once, [e[k] for k in FIELDS]])
    assert len({k for a in actors for k in a[-1]}) == len(actors) * len(FIELDS)
    rates = [round(data[k], 6) for k in ('GuardJustRate', 'JustAvoidRate', 'HeadShotRate',
                                         'NoDamageDefeatedRate', 'BossPlayerSkillPonintRate')]
    assert rates == [1, 1, .5, .5, .1], 'Review skill rules for this game version'
    events = set()
    for group, kind in [('Enemy', 'enemy'), ('Weapon', 'gear'), ('ShopWeapon', 'gear'),
                        ('Attachment', 'horn')]:
        rate = Fraction(str(round(data['EnemyAttackPowerRate' if kind == 'enemy' else 'WeaponAttackPowerRate'], 6)))
        for ladder in data[group + 'GroupList']:
            steps = ladder['Elements']
            for a, b in zip(steps, steps[1:]):
                src, dst = a['ActorName'], b['ActorName']
                if kind == 'gear' and (src not in weapons or dst not in weapons):
                    continue  # Ignore unused placeholders without a field guide entry.
                # First whole score *above* the outgoing tier's threshold.
                gate = int(Fraction(str(round(a['ConvertPointThreshold'], 6))) // rate + 1)
                events.add((gate, kind, src, dst, b.get('Plus', 0)))
    return {'actors': actors, 'events': sorted(events)}


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.path.insert(0, str(ROOT / '.build/deps'))
    import scan_world as game
    boot = game.arc(game.dec(game.raw(game.paths('Pack/Bootup.')[0])))
    blob = next(b for k, b in boot if 'GameBalance/LevelSensorTargetDefine/' in k)
    web = ROOT / 'src/web'
    items = json.loads((web / 'handbook.json').read_bytes())['weapons']
    table = extract(game.parse_byml(blob)[2], {w['id'] for w in items})
    lines = [json.dumps(k) + ':[\n' + ',\n'.join(json.dumps(row, separators=(',', ':')) for row in rows) + '\n]'
             for k, rows in table.items()]
    (web / 'world-level.json').write_text('{\n' + ',\n'.join(lines) + '\n}\n', 'utf8', newline='\n')
    print(len(table['actors']), 'actors,', len(table['events']), 'transitions')
