"""Read the part of the Mendeley archive that is actually published.

Bbox_dataset_classified.zip (doi 10.17632/rz8723t6d7.2) is the last part of a three-part split archive.
The other two parts are not on the dataset page, so only entries stored in this part can be read.
Python's zipfile refuses split archives. This reader corrects the end records in memory (the file on disk
is untouched) and `entries()` returns only the members whose bytes are here.
"""
from __future__ import annotations

import io
import struct
import zipfile
from pathlib import Path

LAST_PART = 2


class _Patched(io.RawIOBase):
    def __init__(self, path: Path):
        self.f = open(path, "rb")
        self.size = path.stat().st_size
        self.at = self.size - 98
        self.f.seek(self.at)
        t = bytearray(self.f.read(98))
        if t[:4] != b"PK\x06\x06" or t[56:60] != b"PK\x06\x07" or t[76:80] != b"PK\x05\x06":
            raise zipfile.BadZipFile("unexpected end records")
        struct.pack_into("<LL", t, 16, 0, 0)  # zip64 end: this disk, disk of the directory
        struct.pack_into("<L", t, 60, 0)  # locator: disk of the zip64 end
        struct.pack_into("<L", t, 72, 1)  # locator: number of disks
        struct.pack_into("<HH", t, 80, 0, 0)  # classic end: this disk, disk of the directory
        self.tail = bytes(t)
        self.pos = 0

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else self.size + off)
        return self.pos

    def read(self, n=-1):
        n = self.size - self.pos if n is None or n < 0 else min(n, self.size - self.pos)
        if n <= 0:
            return b""
        self.f.seek(self.pos)
        b = bytearray(self.f.read(n))
        lo, hi = max(self.pos, self.at), self.pos + n
        if hi > lo:
            b[lo - self.pos:] = self.tail[lo - self.at:hi - self.at]
        self.pos += n
        return bytes(b)

    def close(self):
        self.f.close()
        super().close()


def open_split(path: str | Path) -> zipfile.ZipFile:
    return zipfile.ZipFile(_Patched(Path(path)))


def entries(z: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """Members stored in this part. zipfile's overlap check compares offsets across all parts, which is
    meaningless here, so each member's end is recomputed from this part alone and the check still works."""
    here = sorted((i for i in z.infolist() if i.volume == LAST_PART), key=lambda i: i.header_offset)
    for a, b in zip(here, here[1:]):
        a._end_offset = b.header_offset
    here[-1]._end_offset = z.start_dir
    return [i for i in here if not i.is_dir()]
