"""Build the hand-lettered Chinese, English and Japanese map headings. Requires fontTools only for editing the type."""
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen


# Stroke outlines on a 100x100 grid, y down. Edges have small cuts at the
# terminals, with wide open counters for the smallest sidebar size.
STROKES = {
    # Lowercase Latin for the English wordmark. The common baseline leaves
    # room for the tail of y. Keep the same cut edges as the Chinese strokes.
    'h': [
        '3,2 17,0 19,2 23,1 23,34 29,28 40,24 51,24 61,29 68,38 70,49 70,84 53,85 50,83 50,51 47,44 41,41 34,41 27,45 23,52 23,84 3,85 3,64 5,62 3,61',
    ],
    'y': [
        '0,27 20,24 36,62 49,25 65,24 70,26 57,60 55,61 55,64 43,92 35,102 25,107 12,108 6,107 4,91 17,91 23,88 26,83 15,60 15,57 13,56',
    ],
    'r': [
        '3,26 18,24 21,26 21,37 28,29 37,25 47,24 48,42 36,44 28,49 23,59 23,84 4,85 3,75 4,73 3,71',
    ],
    'u': [
        '3,26 20,24 23,26 23,58 26,66 33,69 41,68 47,63 49,56 49,26 61,25 63,27 65,25 69,25 69,84 52,85 50,77 42,83 32,86 21,85 11,80 5,71 3,60 4,48 3,46',
    ],
    'l': [
        '4,2 20,0 24,2 24,45 22,47 24,48 24,84 8,85 4,83',
    ],
    'e': [
        '67,60 22,60 25,66 32,70 44,70 54,66 56,64 66,75 57,82 45,86 31,86 18,82 8,74 3,63 2,50 6,39 14,30 24,25 36,23 49,25 60,33 66,44 67,51',
    ],
    # Japanese wordmark ハイラル大陸. The two scripts share 大.
    'ハ': [
        '22,17 42,20 39,40 37,41 38,44 32,64 22,83 15,92 1,80 11,64 18,44',
        '54,22 72,14 81,29 87,42 86,45 89,46 99,82 79,90 72,62 63,37',
    ],
    'イ': [
        '77,3 94,15 80,30 76,31 75,34 59,46 39,58 12,69 3,51 28,42 49,30 64,17',
        '45,39 65,31 65,67 63,69 65,71 65,95 46,96 45,92',
    ],
    'ラ': [
        '15,8 50,8 52,10 54,8 85,8 85,25 15,25',
        '6,34 28,34 30,36 32,34 81,34 86,32 96,41 92,57 83,73 72,83 69,83 68,86 53,93 35,98 24,81 43,77 58,71 67,63 73,51 6,51',
    ],
    'ル': [
        '18,12 37,10 37,44 36,56 34,58 35,61 30,76 17,95 2,82 11,70 16,55 18,39',
        '46,7 65,5 65,65 74,58 87,40 99,55 85,74 73,83 70,83 69,86 53,95 44,85 46,79',
    ],
    '陸': [
        '4,6 29,6 36,12 28,39 34,52 35,65 32,75 26,79 19,79 16,66 21,66 23,62 21,51 16,41 22,19 16,19 16,68 17,70 16,72 16,97 4,97',
        '39,12 92,12 92,24 71,24 68,23 67,24 39,24',
        '57,2 71,1 72,34 57,34',
        '35,29 57,29 59,31 61,29 97,29 97,41 35,41',
        '46,39 59,39 55,51 49,57 40,61 34,50 42,46',
        '67,38 80,38 80,45 84,46 86,41 98,44 96,53 92,56 73,56 68,53',
        '57,55 72,55 72,91 57,91',
        '38,62 92,62 92,74 38,74',
        '32,82 78,82 80,84 82,82 97,82 97,95 32,95',
    ],
    '海': [
        '11,3 25,10 24,13 27,14 20,27 3,17 4,14',
        '7,30 14,33 14,35 16,34 25,39 18,53 2,44 3,41',
        '14,57 26,63 21,82 16,96 2,88 5,81 7,81 6,79',
        '39,1 55,4 53,9 81,9 82,11 84,9 97,9 96,18 97,22 46,22 39,31 25,24 31,18 31,16 34,15',
        '36,27 54,27 56,29 58,27 90,27 92,29 89,81 86,93 81,97 62,97 59,89 72,89 74,84 77,38 48,38 42,78 27,78 31,56 33,53 32,50',
        '25,51 46,51 47,52 49,51 95,51 98,52 97,62 66,62 65,60 64,62 25,62',
        '28,75 45,75 46,77 48,75 96,75 95,86 32,86 26,83',
        '55,40 68,40 72,50 58,50',
        '52,64 65,64 69,74 55,74',
    ],
    '拉': [
        '14,3 24,2 25,4 29,3 29,55 30,57 29,59 29,88 26,95 21,97 6,97 3,83 13,83 14,81',
        '3,17 35,17 35,31 21,32 20,30 18,32 3,32 4,27 2,26',
        '2,53 36,43 36,57 7,68 4,67',
        '55,5 73,2 77,19 59,20 59,15 57,14',
        '38,17 54,17 55,19 57,17 94,17 96,19 95,32 75,32 73,31 72,32 39,32',
        '39,39 55,35 60,52 59,55 61,55 66,75 49,79 45,59 46,58 44,57',
        '76,35 94,39 93,44 91,46 92,48 82,85 64,84 70,63 72,62 71,60',
        '34,80 46,80 48,82 50,80 87,80 89,81 90,80 98,80 97,94 65,94 62,93 60,94 33,94',
    ],
    '鲁': [
        '28,0 46,2 43,6 74,6 79,11 68,22 50,22 59,13 36,13 24,23 12,29 3,21 15,14 16,12 18,12',
        '13,19 38,19 40,20 42,19 86,19 88,21 87,49 70,49 69,48 67,49 12,49 13,37 12,36',
        # The last stroke of 鱼 spans both sides of 田 and sits clear of 日.
        '2,54 21,54 23,55 25,54 96,54 98,56 97,62 78,62 76,61 75,62 3,62',
        '14,67 28,67 29,68 31,67 86,67 86,97 71,97 70,96 30,96 29,98 13,98 14,84 13,83',
    ],
    '大': [
        '5,25 24,25 25,27 28,25 63,25 65,26 68,25 93,25 95,28 94,40 90,42 58,42 47,41 40,42 4,42',
        '40,3 54,2 55,4 61,4 59,34 55,50 46,70 37,81 32,83 32,85 12,98 2,82 16,74 27,63 34,50 38,37 39,18 41,16 39,15',
        '58,38 68,55 69,59 72,60 80,70 98,82 87,98 74,90 73,87 70,87 58,75 48,59 45,50',
    ],
    '陆': [
        '5,7 31,7 33,6 40,13 32,39 38,51 40,64 37,75 31,81 21,81 18,68 24,68 26,64 25,54 19,41 24,20 18,20 18,63 17,65 18,66 18,96 4,97 4,76 6,74 4,73',
        '60,3 73,2 76,4 75,55 74,57 75,59 75,86 60,86 60,23 62,20 60,19',
        '43,16 83,16 85,17 86,16 93,16 94,29 87,30 46,30 43,29',
        '39,39 51,39 52,41 54,39 96,39 97,52 84,52 82,51 81,52 39,52',
        '41,60 54,60 54,80 81,80 81,59 94,59 96,60 95,85 94,87 95,88 95,97 81,97 81,94 62,94 61,93 59,94 40,94',
    ],
}
COUNTERS = {
    'e': [(23,40,47,49)],
    '鲁': [(27,25,43,31), (57,25,73,31), (27,37,43,43),
          (57,37,73,43), (30,73,70,79), (30,84,70,90)]
}
# Advance widths in the same hundred-unit grid. Han characters occupy one em.
ADVANCES = {'h':74, 'y':71, 'r':50, 'u':72, 'l':29, 'e':70}


def glyph(char):
    pen = TTGlyphPen(None)
    def contour(points, hole=False):
        # Match TrueType winding so intersecting strokes stay filled.
        area = sum(x*v-y*u for (x,y),(u,v) in zip(points,points[1:]+points[:1]))
        if (area < 0) != hole:
            points.reverse()
        for i,(x,y) in enumerate(points):
            (pen.lineTo if i else pen.moveTo)((10*x,850-10*y))
        pen.closePath()
    for outline in STROKES.get(char,()):
        contour([tuple(map(int,point.split(','))) for point in outline.split()])
    for l,t,r,b in COUNTERS.get(char,()):
        contour([(l,t),(r,t),(r,b),(l,b)],hole=True)
    result = pen.glyph()
    if result.numberOfContours:
        result.flags[0] |= 0x40  # OVERLAP_SIMPLE
    return result


def build():
    fb = FontBuilder(1000, isTTF=True)
    names = {ord(c):f'uni{ord(c):04X}' for c in STROKES}
    glyphs = {'.notdef':glyph(''), **{n:glyph(chr(c)) for c,n in names.items()}}
    fb.setupGlyphOrder(list(glyphs))
    fb.setupCharacterMap(names)
    fb.setupGlyf(glyphs)
    widths = {names[ord(c)]:10*w for c,w in ADVANCES.items()}
    fb.setupHorizontalMetrics({n:(widths.get(n,1000),getattr(g,'xMin',0)) for n,g in glyphs.items()})
    fb.setupHorizontalHeader(ascent=850, descent=-150)
    fb.setupNameTable(dict(familyName='Hyrule Heading',styleName='Regular',
                           fullName='Hyrule Heading',psName='HyruleHeading-Regular',
                           uniqueFontIdentifier='hyrule.heading.2'))
    fb.setupOS2(sTypoAscender=850,sTypoDescender=-150,usWinAscent=850,usWinDescent=150)
    fb.setupPost()
    fb.font['head'].created = fb.font['head'].modified = 3849984000
    fb.font.recalcTimestamp = False
    fb.font.flavor = 'woff'
    fb.save(Path(__file__).resolve().parents[1]/'src/web/heading.woff')


if __name__ == '__main__':
    build()
