"""Build the standalone Windows entry without changing the signed update format.

The launcher reads the final 16 bytes, then the signed manifest. Payload order
and lengths come exclusively from that manifest. No archive member paths run.
"""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import tempfile

MAGIC = b'HYRULE.SFX01'


def pack(launcher, target, raw, files, inputs):
    """Stream verified resources to a new file. Never overwrite a user's file."""
    target = Path(target)
    if set(files) != set(inputs) or 'program' not in files or not 0 < len(raw) <= 131072:
        raise ValueError('Invalid single-file inventory')
    if target.exists():
        raise FileExistsError(target)
    total = launcher.stat().st_size + sum(f['size'] for f in files.values()) + len(raw) + 16
    if shutil.disk_usage(target.parent).free < total + 1024**2:
        raise OSError('Insufficient disk space')
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix='.partial', delete=False) as out:
        tmp = Path(out.name)
    try:
        with tmp.open('wb') as out:
            with launcher.open('rb') as header:
                if header.read(2) != b'MZ':
                    raise ValueError('Missing Windows launcher')
                header.seek(0)
                shutil.copyfileobj(header, out)
            for key in sorted(files):
                item = files[key]
                digest = hashlib.sha256()
                with inputs[key].open('rb') as src:
                    left = item['size']
                    while left:
                        chunk = src.read(min(left, 1024**2))
                        if not chunk:
                            raise ValueError('Truncated input')
                        digest.update(chunk)
                        out.write(chunk)
                        left -= len(chunk)
                    if src.read(1) or digest.hexdigest() != item['sha256']:
                        raise ValueError('Input does not match manifest')
            out.write(raw)
            out.write(struct.pack('<I', len(raw)) + MAGIC)
            if out.tell() != total:
                raise ValueError('Single-file size mismatch')
            out.flush()
            os.fsync(out.fileno())
        if os.name == 'nt':
            tmp.rename(target)
        else:
            os.link(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
