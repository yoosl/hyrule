"""Read the subset of BYML used by scene and actor placement records."""
import struct


def scene(data):
    endian, order = {b'YB': ('<', 'little'), b'BY': ('>', 'big')}[data[:2]]
    u32 = struct.Struct(endian + 'I').unpack_from
    types = {i: struct.Struct(endian + fmt).unpack_from
             for i, fmt in enumerate('ifIqQd', 0xd1)}
    remaining = len(data) + 1

    def small(start):
        return int.from_bytes(data[start:start+3], order)

    def strings(offset):
        if not offset:
            return []
        if data[offset] != 0xc2:
            raise ValueError('Invalid table')
        count = small(offset + 1)
        start = offset + 4
        if start + 4 * (count + 1) > len(data):
            raise ValueError('Truncated table')
        words = []
        left = offset + u32(data, start)[0]
        for k in range(count):
            right = offset + u32(data, start + 4 * (k + 1))[0]
            if not left <= right <= len(data):
                raise ValueError('Invalid string')
            words.append(data[left:right].rstrip(b'\0').decode())
            left = right
        return words

    key_at, word_at, root = struct.unpack_from(endian + 'III', data, 4)
    keys, values = strings(key_at), strings(word_at)

    def read(kind, at, depth):
        if kind == 0xa0:
            return values[u32(data, at)[0]]
        if kind == 0xd0:
            return bool(u32(data, at)[0])
        if kind in (0xc0, 0xc1):
            return group(u32(data, at)[0], depth + 1)
        if kind in (0xff, 0xa1, 0xa2):  # binary payloads are never used by the survey
            return None
        return types[kind](data, at if kind < 0xd4 else u32(data, at)[0])[0]

    def group(offset, depth):
        nonlocal remaining
        count = small(offset + 1)
        remaining -= count + 1
        if depth > 64 or remaining < 0:
            raise ValueError('Overly complex scene')
        start = offset + 4
        if data[offset] == 0xc0:
            body = (start + count + 3) & ~3
            return [read(data[start + i], body + i * 4, depth) for i in range(count)]
        if data[offset] == 0xc1:
            return {keys[small(p)]: read(data[p+3], p + 4, depth)
                    for p in range(start, start + count * 8, 8)}
        raise ValueError('Unknown scene format')

    return group(root, 0)
