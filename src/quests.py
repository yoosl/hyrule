"""Adventure log metadata and optional local, read-only step descriptions."""
import json
import re
import struct
from pathlib import Path

from map_icons import _archive, _member, local_folders, DICTIONARY, decompress_member

# Only decode known message banks. A repack can use a different index offset.
BANKS = {
    'zh-CN': ('Mals/CNzh.Product.142.sarc.zs', 3532389024, 1525538,
              'a702b2af937cb1e2508752b49a6f68c3807ae4861d5fec331dea8e492fc4be9b'),
    'en': ('Mals/USen.Product.142.sarc.zs', 3551203120, 1798330,
           'cc2c8c4f456ea62b97b125d19d06e792fc364d13758b8481a9bd554fd41f1470'),
    'ja': ('Mals/JPja.Product.142.sarc.zs', 3546492432, 1705262,
           '4f4f22fed543d3d128dfedeea00d3889e20020895a476f5e0afb896eaa32dde4')
}


def _plain(raw):
    # Skip MSBT formatting and dynamic control codes, never render game HTML.
    i = 0
    text = bytearray()
    while i+1 < len(raw):
        c = int.from_bytes(raw[i:i+2], 'little')
        if not c:
            break
        if c == 14:
            i += 8 + int.from_bytes(raw[i+6:i+8], 'little')
        elif c == 15:
            i += 6
        else:
            if c >= 32 or c == 10:
                text.extend(raw[i:i+2])
            i += 2
    return text.decode('utf-16-le').strip()


def _messages(data):
    def u(buf, pos):
        return struct.unpack_from('<I', buf, pos)[0]
    sections = {}
    at = 32
    for _ in range(struct.unpack_from('<H', data, 14)[0]):
        end = at + 16 + u(data, at+4)
        sections[bytes(data[at:at+4])] = data[at+16:end]
        at = (end+15) & ~15
    labels, text = sections[b'LBL1'], sections[b'TXT2']
    offsets = [u(text, 4+i*4) for i in range(u(text, 0))] + [len(text)]
    result = {}
    for n in range(u(labels, 0)):
        count, pos = struct.unpack_from('<II', labels, 4+n*8)
        for _ in range(count):
            end = pos + 1 + labels[pos]
            label = bytes(labels[pos+1:end]).decode('ascii')
            i = u(labels, end)
            pos = end+4
            if label != 'Name':
                result[label] = _plain(text[offsets[i]:offsets[i+1]])
    return result


def local_log(home, lang):
    """Quest text remains in memory on this desktop and is never sent to phones."""
    for folder in local_folders(home):
        try:
            with (folder/'romfs.bin').open('rb') as stream:
                raw = _member(stream, folder, BANKS[lang])
                dictionaries = _member(stream, folder, DICTIONARY)
            data = decompress_member(dictionaries, raw)
            return {m[1].decode('ascii'):_messages(buf) for name, buf in _archive(data)
                    if (m := re.fullmatch(rb'ChallengeMsg/Info_(\w+)\.msbt', name))}
        except (OSError, ValueError, OverflowError):
            continue
        except Exception:
            # No optional native codec or an incompatible message table.
            break
    return {}


def catalog(web: Path):
    data = json.loads((web/'adventure.json').read_bytes())
    guides = json.loads((web/'shrine-guides.json').read_bytes())
    for shrine in data['shrines']:
        shrine['guide'] = guides[str(shrine['id'])]
    # NotReady=-1, Ready=0, active steps=1..N-1, Complete=N. Use the
    # actual enum of each quest. A missing field stays unknown.
    index = {}
    for q in data['quests']:
        values = q.pop('values')
        if len(values) != len(q['steps'])+2 or len(set(values)) != len(values):
            raise ValueError('Invalid adventure stages')
        index[q.pop('key')] = q['id'], {v:i-1 for i, v in enumerate(values)}
    return data, index
