"""Read the local surface height grid, only on request. No game data is written."""
from array import array
import math
import re
import struct
import sys
from threading import Lock

from map_icons import DICTIONARY, _archive, _member, local_folders

# Tiles are 1 km squares. Values are sampled at the centre of each 10 m cell.
ENTRY = re.compile(rb'"path"\s*:\s*"UI/Map/HeightMap/G_(\d\d)-(\d\d)\.bhtmp\.zs"\s*,'
                   rb'\s*"offset"\s*:\s*(\d{1,14})\s*,\s*"size"\s*:\s*(\d{1,6})\s*}')
HEADER = struct.pack('<4I', 100, 100, 0, 0)
SIZE = 80016


def entries(folder, pattern=ENTRY):
    index = folder/'index.json'
    limit = 64 << 20
    if index.stat().st_size > limit:
        raise ValueError('Oversized index')
    with index.open('rb') as f:
        table = {}
        for match in pattern.finditer(f.read(limit)):
            x, y, offset, size = map(int, match.groups())
            if x >= 12 or y >= 10 or (x, y) in table or not 0 < size <= SIZE + 1024:
                raise ValueError('Invalid surface entry')
            table[x, y] = offset, size
    if len(table) != 120:
        raise ValueError('Incomplete surface grid')
    return table


def unpack_grid(blocks):
    grid = array('h', [0]) * 1200000
    valid = 0
    for x, y, block in blocks:
        if len(block) != SIZE or not block.startswith(HEADER):
            raise ValueError('Invalid height tile')
        i = x * 100 + y * 120000
        for row in range(100):
            # Height and occupancy are separate floats. Ignore missing samples
            # and sentinel depths rather than creating spikes in the terrain.
            start = 16 + row * 800
            for col, (z, flag) in enumerate(struct.iter_unpack('<ff', block[start:start+800])):
                if flag not in (0, 1) or not math.isfinite(z):
                    raise ValueError('Invalid height sample')
                if flag and -394 <= z <= 1106:
                    grid[i + col] = round((z - 106) * 4)
                    valid += 1
                else:
                    grid[i + col] = -32768
            i += 1200
    if valid < 1188000:
        raise ValueError('Unsupported height coverage')
    if sys.byteorder != 'little':
        grid.byteswap()
    return grid.tobytes()


def read_grid(folder, pattern, decode):
    import zstandard as zs
    table = entries(folder, pattern)
    with (folder/'romfs.bin').open('rb') as stream:
        bank = zs.ZstdDecompressor().decompress(_member(stream, folder, DICTIONARY))
        codecs = {}
        for _, buf in _archive(bank):
            d = zs.ZstdCompressionDict(bytes(buf))
            codecs[d.dict_id()] = zs.ZstdDecompressor(dict_data=d)

        def blocks():
            for (x, y), (offset, size) in sorted(table.items(), key=lambda item: item[1][0]):
                stream.seek(offset)
                frame = stream.read(size)
                info = zs.get_frame_parameters(frame)
                if (info.content_size != SIZE or info.window_size > 1 << 20
                        or info.dict_id not in codecs):
                    raise ValueError('Unsupported height frame')
                yield x, y, codecs[info.dict_id].decompress(frame, max_output_size=SIZE)
        return decode(blocks())


def read_surface(folder):
    return read_grid(folder, ENTRY, unpack_grid)


class Surface:
    def __init__(self, home):
        self.home = home
        self.data = None
        self.lock = Lock()

    def get(self):
        with self.lock:
            if self.data is None:
                for folder in local_folders(self.home):
                    try:
                        self.data = read_surface(folder)
                    except Exception:
                        # A missing codec, unsupported revision or truncated ROM
                        # must not prevent trying the next local installation.
                        continue
                    break
            return self.data
