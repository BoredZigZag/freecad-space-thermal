# SPDX-License-Identifier: MIT OR Apache-2.0
"""Immutable, disk-backed buffers for large project members and SQLite rows."""
from hashlib import sha256
import mmap
import tempfile

BLOCK = 1 << 20
INLINE = 8 * BLOCK
MEMBER_LIMIT = 1 << 30
PACKAGE_LIMIT = 5 << 30


def blocks(data):
    view = memoryview(data)
    for start in range(0, len(view), BLOCK):
        yield view[start:start+BLOCK]


class Mapped(mmap.mmap):
    """Read-only mapping. The OS retains the temporary file until the last view closes."""
    def __eq__(self, other):
        if not isinstance(other, (bytes, bytearray, mmap.mmap, memoryview)):
            return NotImplemented
        return len(self) == len(other) and all(a == b for a, b in zip(blocks(self), blocks(other)))

    def __ne__(self, other):
        return not self == other


def freeze(data):
    if isinstance(data, memoryview) and data.readonly and isinstance(data.obj, (bytes, Mapped)):
        return data
    return data if isinstance(data, (bytes, Mapped)) else bytes(data)


def spool(parts, size):
    from .persistence import reject
    if not 0 < size <= MEMBER_LIMIT:
        reject("package_limit")
    with tempfile.TemporaryFile() as temp:
        written = 0
        for part in parts:
            written += len(part)
            if written > size:
                reject("package_limit")
            temp.write(part)
        if written != size:
            reject("package_limit")
        temp.flush()
        return Mapped(temp.fileno(), size, access=mmap.ACCESS_READ)


def read_member(stream, size, inline=INLINE):
    from .persistence import reject
    if not 0 <= size <= MEMBER_LIMIT:
        reject("package_limit")

    def chunks():
        left = size
        while left:
            part = stream.read(min(BLOCK, left))
            if not part or len(part) > left:
                reject("package_limit")
            left -= len(part)
            yield part
        if stream.read(1):
            reject("package_limit")

    return b"".join(chunks()) if size <= inline else spool(chunks(), size)


def create_storage(db):
    db.execute("CREATE TABLE IF NOT EXISTS bulk_parts (owner TEXT, seq INTEGER, data BLOB NOT NULL, "
               "PRIMARY KEY(owner,seq)) WITHOUT ROWID")


def store_blob(db, owner, data, *, replace=False):
    """Caller owns the transaction. SQLite's single-value limit is less than 1 GiB."""
    from .persistence import reject
    if len(data) > MEMBER_LIMIT:
        reject("package_limit")
    if replace:
        db.execute("DELETE FROM bulk_parts WHERE owner=?", (owner,))
    if len(data) <= INLINE:
        return data
    db.executemany("INSERT INTO bulk_parts VALUES(?,?,?)",
                   ((owner, i, part) for i, part in enumerate(blocks(data))))
    # SQLite distinguishes this text marker from all legacy BLOB contents.
    return f"{len(data)}:{sha256(data).hexdigest()}"


def restore_blob(db, owner, value):
    from .persistence import reject
    if isinstance(value, bytes):
        return value
    length, _, digest = value.partition(":")
    if not length.isdecimal() or len(length)>10 or len(digest)!=64:
        reject("artifact_integrity")

    def chunks():
        cursor = db.execute("SELECT seq,data FROM bulk_parts WHERE owner=? ORDER BY seq", (owner,))
        for i, (seq, data) in enumerate(cursor):
            if i != seq or not 0 < len(data) <= BLOCK:
                reject("artifact_integrity")
            yield data

    raw = spool(chunks(), int(length))
    if sha256(raw).hexdigest() != digest:
        reject("artifact_integrity")
    return raw


def collect(parts, limit):
    from .persistence import reject
    with tempfile.SpooledTemporaryFile(max_size=INLINE) as target:
        size = 0
        for part in parts:
            size += len(part)
            if size > limit:
                reject("input_limit")
            target.write(part)
        if size > INLINE:
            target.flush()
            return Mapped(target.fileno(), size, access=mmap.ACCESS_READ)
        target.seek(0)
        return target.read(size)
