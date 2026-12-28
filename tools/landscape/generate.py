"""Isolated worker for the desktop client. No network or save-file access."""
import os
from pathlib import Path
import sys

for name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[name] = '1'
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import preview
import mainland
import districts
import ground
import cliffs
import shafts
from building_tiles import DISTRICTS
from terrain import read_surface


def progress(stage, value):
    print('@progress', stage, int(value), flush=True)


def generate(source, job, stripes):
    progress('surface', 10)
    out = job / '.landscape'
    scratch = job / 'survey'
    out.mkdir()
    scratch.mkdir()
    if getattr(sys, 'frozen', False):
        preview.WORK = Path(sys.executable).parent
    preview.STRIPES[:] = stripes
    preview.OUTPUT = shafts.OUTPUT = out
    mainland.WORK = cliffs.WORK = scratch
    (out / 'surface.bin').write_bytes(read_surface(source))
    game = preview.Game(source)
    try:
        progress('survey', 12)
        rows = mainland.placements(game, scratch / 'survey.json', mainland.accepted)
        mainland.build(game, rows, out / 'mainland',
                       lambda f: progress('buildings', 20 + 20*f))
        items = list(mainland.selected(game, rows))
        for i, key in enumerate((*preview.AREAS, *DISTRICTS)):
            progress('regions', 40 + i)
            if key in preview.AREAS:
                preview.batch(game, key)
            else:
                zone = DISTRICTS[key]
                preview.batch(game, key, zone, districts.plans(game, items, *zone))
        progress('ground', 57)
        ground.generate(game, out / 'ground', lambda n: progress('ground', 57+n))
        progress('cliffs', 83)
        rows.extend(cliffs.entrances(game))
        rocks = [r for r in rows if cliffs.ACTORS.match(r[0]) or r[0].startswith('CaveEntrance_')]
        cliffs.build(game, sorted(rocks, key=lambda r:r[0]), out / 'cliffs')
        progress('shafts', 96)
        shafts.generate(game)
    finally:
        game.close()


if __name__ == '__main__':
    if len(sys.argv) != 8:
        sys.exit('Launch this tool from Hyrule.')
    folder, target, *maps = map(Path, sys.argv[1:])
    generate(folder, target, maps)
