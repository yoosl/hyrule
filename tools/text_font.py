"""Build Hyrule Heading text sizes from the original lettering and Noto Sans SC VF.

Editing only: fontTools + pyclipper. The client ships prebuilt faces. The display
wordmarks in heading.woff remain exactly as drawn in title_font.py.
"""
import argparse
from io import BytesIO
import os
from pathlib import Path

import pyclipper as clip
from fontTools import subset
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from title_font import STROKES, glyph

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT/'src/web'
FAMILY = 'Hyrule Heading'


def repertoire():
    # Include common Chinese even when it occurs only in a user's pin or path.
    chars = set(bytes((a,b)).decode('gb2312','ignore')
                for a in range(0xb0,0xf8) for b in range(0xa1,0xff))
    for start, stop in [(32,127),(160,384),(0x2000,0x2070),(0x3000,0x3040),(0xff01,0xff60)]:
        chars.update(map(chr,range(start,stop)))
    for p in [*WEB.iterdir(), *(ROOT/'src').iterdir(), *(ROOT/'data').glob('*.json'), ROOT/'docs/client/更新日志.md']:
        if p.suffix in ('.js','.css','.html','.json','.py','.cs','.md'):
            chars.update(p.read_text('utf8'))
    return ''.join(sorted(chars))


def trim(font, text):
    options = subset.Options()
    options.hinting = False
    options.layout_features = []
    options.name_IDs = [0,1,2,3,4,5,6,13,14]
    options.drop_tables += ['BASE','vhea','vmtx','GDEF','GPOS','GSUB','STAT']
    small = subset.Subsetter(options=options)
    small.populate(text=text)
    small.subset(font)


def optical(char, ref, bold):
    # Merge intersections before removing ink. Preserve counters (especially 鲁)
    # and align the original hand-cut forms with the surrounding x-height.
    art = glyph(char)
    union = clip.Pyclipper()
    start = 0
    for end in art.endPtsOfContours:
        union.AddPath(list(art.coordinates[start:end+1]),clip.PT_SUBJECT,True)
        start = end+1
    paths = union.Execute(clip.CT_UNION,clip.PFT_NONZERO)
    offset = clip.PyclipperOffset()
    offset.AddPaths(paths,clip.JT_MITER,clip.ET_CLOSEDPOLYGON)
    thin = (6 if bold else 18) if char.isascii() else (5 if bold else 13)
    paths = offset.Execute(-thin)
    x, y = zip(*(point for path in paths for point in path))
    left, right = ref.xMin,ref.xMax
    if char == 'l':
        left, right = (76,245) if bold else (83,218)
    bottom, top = (ref.yMin,ref.yMax) if char.isascii() else (-92,853)
    sx, sy = (right-left)/(max(x)-min(x)),(top-bottom)/(max(y)-min(y))
    dx, dy = left-sx*min(x), bottom-sy*min(y)
    pen = TTGlyphPen(None)
    for path in paths:
        for i,(u,v) in enumerate(reversed(path)):
            (pen.lineTo if i else pen.moveTo)((round(dx+sx*u),round(dy+sy*v)))
        pen.closePath()
    return pen.glyph()


def terminals(g):
    # Angle exposed ends of straight strokes only. Leave counters, curves and
    # joins alone. Cuts are in 1/1000 em, small enough for dense map labels.
    if g.numberOfContours <= 0:
        return
    start = 0
    for end in g.endPtsOfContours:
        pts = g.coordinates[start:end+1]
        for i,(x,y) in enumerate(pts):
            j = (i+1) % len(pts)
            u,v = pts[j]
            if y != v or not 66 <= abs(u-x) <= 195:
                continue
            if not (g.flags[start+i] & g.flags[start+j] & 1):
                continue
            a,b = pts[i-1]
            c,d = pts[(j+1)%len(pts)]
            if a == x and c == u and min(abs(y-b),abs(y-d)) >= 105 and (b-y)*(d-y)>0:
                # Clockwise outer contours only: top left and bottom right.
                if (u-x)*(y-b)>0:
                    g.coordinates[start+i] = (x,y+(-1 if y>b else 1)*min(15,abs(u-x)//10))
        start = end+1


def write_face(font, path):
    # Windows can hold the private font open while the development client runs.
    buf = BytesIO()
    font.save(buf)
    if not path.exists() or path.read_bytes() != buf.getvalue():
        path.write_bytes(buf.getvalue())
    print(path.name,len(font.getBestCmap()),'characters',path.stat().st_size,'bytes',flush=True)


def make_face(source, bold):
    font = TTFont(source,recalcTimestamp=False)
    if font['name'].getDebugName(1) != 'Noto Sans SC' or font['head'].unitsPerEm != 1000:
        raise ValueError('Expected the 1000 UPM Noto Sans SC variable TrueType font.')
    trim(font,repertoire())
    instantiateVariableFont(font,{'wght':800 if bold else 610},inplace=True,optimize=False)
    cmap = font.getBestCmap()
    outlines = font['glyf']
    for name in sorted(set(cmap.values())):
        terminals(outlines[name])
    for c in STROKES:
        name = cmap[ord(c)]
        g = optical(c,outlines[name],bold)
        g.recalcBounds(outlines)
        outlines[name] = g
        font['hmtx'][name] = (font['hmtx'][name][0],g.xMin)
    # Four-point favorite marker used by the UI, absent from the source font.
    name = 'spark'
    pen = TTGlyphPen(None)
    for i,pt in enumerate([(500,842),(625,503),(971,365),(625,240),
                           (500,-102),(375,240),(29,365),(375,503)]):
        (pen.lineTo if i else pen.moveTo)(pt)
    pen.closePath()
    outlines[name] = pen.glyph()
    font['hmtx'][name] = (1000,29)
    for table in font['cmap'].tables:
        if table.isUnicode() and table.format in (4,12):
            table.cmap[0x2726] = name
    style = 'Bold' if bold else 'Regular'
    names = font['name']
    names.names = [n for n in names.names if n.nameID in (0,14)]
    for key,value in {1:FAMILY,2:style,3:'hyrule.text.1.'+style,4:FAMILY+' '+style,
                      5:'Version 1.000',6:'HyruleHeading-'+style,13:(WEB/'OFL.txt').read_text('utf8')}.items():
        names.setName(value,key,3,1,0x409)
    head, os2, hhea = font['head'],font['OS/2'],font['hhea']
    head.created = head.modified = 3849984000
    head.macStyle = 1 if bold else 0
    os2.usWeightClass = 700 if bold else 400
    os2.fsSelection = 32 if bold else 64
    hhea.ascent = os2.sTypoAscender = 900
    hhea.descent = os2.sTypoDescender = -200
    hhea.lineGap = os2.sTypoLineGap = 0
    os2.usWinAscent,os2.usWinDescent = 960,260
    font.flavor = 'woff' if bold else None
    path = WEB/('hyrule-bold.woff' if bold else 'hyrule.ttf')
    write_face(font,path)
    if not bold:
        # The offline repair WebView has no HTTP server and a 2 MiB HTML limit.
        text = ''.join(p.read_text('utf8') for p in (WEB/'recovery.html',WEB/'en.json',WEB/'ja.json',*sorted((ROOT/'src').glob('*.py'))))
        trim(font,text+''.join(map(chr,range(32,127))))
        font.flavor = 'woff'
        write_face(font,WEB/'recovery.woff')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',nargs='?',type=Path,
                        default=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/NotoSansSC-VF.ttf')
    args = parser.parse_args()
    for heavy in [False,True]:
        make_face(args.source,heavy)
