"""Small binary patches for the program object only.

A versioned zlib stream contains literal runs (length, bytes) and base-file
copies (length with the high bit set, offset). All integers are little-endian.
The signed release binds the base, patch and output digests. No file names,
commands, nested streams, or output-to-output references are accepted.
"""
import hashlib
import re
import struct
import zlib

FORMAT = 'hyrule-copy-v1'
MAGIC = b'HYDL\x01'
LIMIT = 64 * 1024**2
MAX_RUNS = 131072
COPY = 1 << 31
WORD = struct.Struct('<I')
HASH = re.compile(r'[0-9a-f]{64}')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def descriptor(release):
    """Ignore unknown or invalid optional extensions to a verified manifest."""
    patch = release.get('delta')
    target = release['files']['program']
    if not isinstance(patch, dict) or patch.get('format') != FORMAT:
        return None
    if not all(isinstance(patch.get(k), str) and HASH.fullmatch(patch[k])
               for k in ('base', 'sha256')):
        return None
    if (type(patch.get('size')) is not int or
            not len(MAGIC) < patch['size'] < target['size'] <= LIMIT or
            patch['sha256'] in {f['sha256'] for f in release['files'].values()}):
        return None
    return patch


def apply(base, patch, spec, target, stopped=None):
    """Reconstruct only in memory. Fail closed before returning any output."""
    size = target['size']
    if not (0 < len(base) <= LIMIT and len(patch) == spec['size'] < size <= LIMIT
            and spec['format'] == FORMAT and patch.startswith(MAGIC)
            and sha(patch) == spec['sha256'] and sha(base) == spec['base']):
        raise ValueError('Patch or base mismatch')
    limit = size + MAX_RUNS*8
    decoder = zlib.decompressobj()
    try:
        data = decoder.decompress(patch[len(MAGIC):], limit+1)
    except zlib.error as error:
        raise ValueError('Invalid patch stream') from error
    if len(data) > limit or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError('Invalid patch length')
    out = bytearray()
    pos = runs = 0
    while pos < len(data):
        if stopped and stopped():
            raise InterruptedError()
        runs += 1
        if runs > MAX_RUNS or pos+4 > len(data):
            raise ValueError('Invalid instruction')
        op = WORD.unpack_from(data, pos)[0]
        pos += 4
        n = op & (COPY-1)
        if not 0 < n <= size-len(out):
            raise ValueError('Output exceeds signed bounds')
        if op & COPY:
            if pos+4 > len(data):
                raise ValueError('Missing source offset')
            start = WORD.unpack_from(data, pos)[0]
            pos += 4
            if start+n > len(base):
                raise ValueError('Invalid source range')
            out.extend(memoryview(base)[start:start+n])
        else:
            if pos+n > len(data):
                raise ValueError('Truncated literal')
            out.extend(memoryview(data)[pos:pos+n])
            pos += n
    if len(out) != size or sha(out) != target['sha256']:
        raise ValueError('Reconstructed program mismatch')
    return out


def _extent(a, b, length):
    """Length of a matching prefix, using bulk comparisons for long runs."""
    n = 0
    while n+65536 <= length and a[n:n+65536] == b[n:n+65536]:
        n += 65536
    for step in (32768,16384,8192,4096,2048,1024,512,256,128,64,32,16,8,4,2,1):
        if n+step <= length and a[n:n+step] == b[n:n+step]:
            n += step
    return n


def build(base, target):
    """Find identical runs even after insertions shift compressed bundle entries."""
    if not (0 < len(base) <= LIMIT and 0 < len(target) <= LIMIT) or base == target:
        return None
    # Use content anchors rather than aligned blocks. In compressed binaries a
    # zero followed by a nonzero byte appears about once every 256 bytes.
    anchor = re.compile(rb'\x00(?=[^\x00])')
    index = {}
    for i, m in enumerate(anchor.finditer(base)):
        if i >= 524288:
            break
        loc = m.start()
        index.setdefault(base[loc:loc+24], loc)
    ops = bytearray()
    runs = pos = scan = 0
    a, b = memoryview(base), memoryview(target)
    for _ in range(524288):
        match = anchor.search(target, scan)
        if not match:
            break
        here = match.start()
        scan = here+1
        there = index.get(target[here:here+24])
        if there is None:
            continue
        # Extend backwards without touching a previous run, then forwards
        # to the next changed byte. Bound backwards work on repetitive data.
        back = min(here-pos, there, 4096)
        left = _extent(a[there-back:there][::-1], b[here-back:here][::-1], back)
        right = _extent(a[there:], b[here:], min(len(a)-there, len(b)-here))
        if left+right < 32:
            continue
        if here-left > pos:
            ops.extend(WORD.pack(here-left-pos))
            ops.extend(b[pos:here-left])
            runs += 1
        ops.extend(WORD.pack(COPY | (left+right)))
        ops.extend(WORD.pack(there-left))
        runs += 1
        if runs >= MAX_RUNS:
            return None
        pos = scan = here+right
    if pos < len(b):
        ops.extend(WORD.pack(len(b)-pos))
        ops.extend(b[pos:])
    patch = MAGIC + zlib.compress(ops, 6)
    if len(patch) >= len(target):
        return None
    spec = dict(format=FORMAT, base=sha(base), size=len(patch), sha256=sha(patch))
    output = dict(size=len(target), sha256=sha(target))
    if apply(base, patch, spec, output) != target:
        raise ValueError('Patch failed round-trip verification')
    return spec, patch
