"""Optional local map symbols. No game files are distributed or cached on disk."""
import base64
import hashlib
import os
from pathlib import Path
import re
import struct
import zlib

# Only parse known layout and dictionary revisions. Both can move in a repacked ROM.
DICTIONARY = ('Pack/ZsDic.pack.zs', 4765109568, 108344,
              'b3fe439759d4ea1786d1ab8c62b75d6f713ac65ebf35c7d734f2ddfcc7a931d3')
LAYOUT = ('UI/LayoutArchive/Common.Product.140.Nin_NX_NVN.blarc.zs', 14239551440, 6237603,
          '613af5ec5547e27a025d0b603ef91fa48912c5109c1fffb7917276d1fd98d424')
SYMBOLS = {
    'Dungeon_L_FrameIcon':'shrine', 'ArrivalPoint_L_FrameIcon':'root', 'Tower_03':'tower',
    'CaveM_72x72':'cave', 'CaveS_72x72':'well', 'CaveL_72x72':'chasm',
    'Korok':'korok', 'Korok_x2':'carry', 'BuildingStableInn_58x58':'stable',
    'BuildingVillage_58x58':'town', 'ShopGeneral_58x58':'shop', 'ShopInn_58x58':'inn',
    'ShopArmor_58x58':'armor', 'ShopDyeing_58x58':'dye', 'ShopJewelery_58x58':'jewel',
    'TreasureBox_72x72':'chest', 'DragonTears_00':'tear', 'Relief_00':'tablet',
    'Ore_72x72':'ore', 'RecycleBox_00':'device', 'Human_72x72':'npc', 'Leaf_72x72':'herb',
    'Skull_72x72':'boss', 'Star_72x72':'star', 'IconTreasure_72x72':'zgwbox', 'Weapon_72x72':'weapon',
}


def _member(stream, folder, spec):
    name, offset, size, digest = spec
    def read_at(pos):
        stream.seek(pos)
        buf = stream.read(size)
        if len(buf) == size and hashlib.sha256(buf).hexdigest() == digest:
            return buf
    buf = read_at(offset)
    if buf:
        return buf
    index = folder/'index.json'
    if index.stat().st_size <= 64 << 20:
        pattern = rb'"path"\s*:\s*"' + re.escape(name.encode()) + rb'"\s*,\s*"offset"\s*:\s*(\d{1,14})\b'
        with index.open('rb') as f:
            match = re.search(pattern, f.read(64 << 20))
        if match and int(match[1]) != offset:
            buf = read_at(int(match[1]))
            if buf:
                return buf
    raise ValueError('Unsupported UI archive')


def _archive(data):
    offset = struct.unpack_from('<I', data, 12)[0]
    count = struct.unpack_from('<H', data, 26)[0]
    for _, key, start, end in struct.iter_unpack('<IIII', data[32:32+16*count]):
        i = 40 + count*16 + (key & 0xffffff)*4
        yield data[i:data.index(b'\0', i)], memoryview(data)[offset+start:offset+end]


def _textures(data):
    def u(pos):
        return struct.unpack_from('<I', data, pos)[0]
    for i in range(u(36)):
        off = u(u(40)+8*i)
        pos = u(off+96)
        length = struct.unpack_from('<H', data, pos)[0]
        name = bytes(data[pos+2:pos+2+length]).decode().partition('^')[0]
        key = SYMBOLS.get(name.removeprefix('MapIcon'))
        if key:
            yield key, u(off+36), u(off+40), u(off+28), 1 << (u(off+52) & 7), u(u(off+112))


def _pixels(decoder, data, w, h, fmt, height, origin):
    # Rearrange Tegra block-linear 4x4 tiles into scanline order for the decoder.
    if fmt not in (0x1d01, 0x2d06) or not (0 < w <= 192 and 0 < h <= 192):
        raise ValueError('Unsupported map icon')
    unit = 8 if fmt == 0x1d01 else 16
    nx, ny = (w+3)//4, (h+3)//4
    pitch = (nx*unit+63)//64
    blocks = bytearray(nx*ny*unit)
    for y in range(ny):
        base = y//(8*height)*512*height*pitch + (y//8 % height)*512 + (y%8//2)*64 + y%2*16
        for x in range(nx):
            b = x*unit
            pos = origin + base + b//64*512*height + (b%64//32)*256 + (b%32//16)*32 + b%16
            i = (y*nx+x)*unit
            blocks[i:i+unit] = data[pos:pos+unit]
    if unit == 8:
        alpha = decoder.decode_bc4(bytes(blocks), w, h)[2::4]
        return bytes([255])*(w*h), alpha
    bgra = decoder.decode_astc(bytes(blocks), w, h, 4, 4)
    return bgra[2::4], bgra[3::4]


def _png(key, w, shade, alpha):
    # Layout padding varies a lot between stamps and travel icons.
    visible = [i for i, a in enumerate(alpha) if a > 12]
    left = min(i%w for i in visible)
    right = max(i%w for i in visible)+1
    top, bottom = visible[0]//w, visible[-1]//w+1
    color = (255, 246, 210)
    if key in ('shrine','root','tower','device'):
        color = (125, 228, 255)
    elif key in ('korok','carry','chest','star','tear'):
        color = (255, 218, 114)
    elif key in ('boss','chasm'):
        color = (255, 153, 125)
    elif key == 'zgwbox':
        color = (150, 239, 214)
    elif key == 'herb':
        color = (196, 235, 144)
    rgb = [bytes(c*v//255 for c in color) for v in range(256)]
    pixels = bytearray()
    for y in range(top, bottom):
        pixels.append(0)
        for i in range(y*w+left, y*w+right):
            pixels.extend(rgb[shade[i]])
            pixels.append(alpha[i])
    def chunk(tag, buf):
        return struct.pack('>I', len(buf))+tag+buf+struct.pack('>I', zlib.crc32(tag+buf))
    header = struct.pack('>IIBBBBB', right-left, bottom-top, 8, 6, 0, 0, 0)
    png = b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR', header)+chunk(b'IDAT', zlib.compress(pixels))+chunk(b'IEND', b'')
    return 'data:image/png;base64,' + base64.b64encode(png).decode('ascii')


def decompress_member(dictionaries, layout):
    import zstandard as zs
    raw = zs.ZstdDecompressor().decompress(dictionaries)
    wanted = zs.get_frame_parameters(layout).dict_id
    dictionary = next(d for _, buf in _archive(raw)
                      if (d := zs.ZstdCompressionDict(bytes(buf))).dict_id() == wanted)
    archive = zs.ZstdDecompressor(dict_data=dictionary).decompress(layout)
    return archive


def _read(folder):
    with (folder/'romfs.bin').open('rb') as f:
        dictionaries = _member(f, folder, DICTIONARY)
        layout = _member(f, folder, LAYOUT)
    import texture2ddecoder
    archive = decompress_member(dictionaries, layout)
    data = next(buf for name, buf in _archive(archive) if name == b'timg/__Combined.bntx')
    return {key:_png(key, w, *_pixels(texture2ddecoder, data, w, h, *fmt))
            for key, w, h, *fmt in _textures(data)}


def local_folders(home):
    """Use the same local launcher roots as save discovery, independent of manual save selection."""
    from saves import game_roots
    try:
        games = [Path(os.environ['TOTK_GAME'])] if os.environ.get('TOTK_GAME') else []
        games.extend(game for game, _ in game_roots(home))
        for game in dict.fromkeys(games):
            if not game.is_absolute() or str(game).startswith('\\\\'):
                continue
            yield game/'romfs'
    except (OSError, ValueError, RuntimeError):
        return


def local_icons(home):
    try:
        for folder in local_folders(home):
            try:
                return _read(folder)
            except (OSError, ValueError, ImportError, OverflowError, StopIteration, struct.error):
                continue
    except Exception:
        # Optional codecs and launcher metadata must never prevent offline startup.
        pass
    return {}
