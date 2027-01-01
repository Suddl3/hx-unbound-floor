"""Pictures a send has drawn before, kept on this PC in one file, so the next send draws only the new ones.

A picture is found by what makes it: its file's bytes, how it is drawn (kind, size, layout) and the code that draws it. A file
that changed is another picture, whatever its name; nothing is ever looked up by a name or a time.

The file: "HXDRAWN1", u32 length of a JSON list [[key, length, CRC-32]], the list, the pictures one after the other. One that is
damaged, or cannot be read or written, only costs time: the pictures are drawn as without it."""
import hashlib
import json
import os
import struct
import zlib

MAGIC = b"HXDRAWN1"


def _code():
    """What draws, as bytes: the modules and Pillow's version. None when a module's source cannot be read."""
    import PIL

    import art_map
    import bg_store
    import stage_art
    said = hashlib.sha256(PIL.__version__.encode())
    try:
        for module in (art_map, bg_store, stage_art):
            with open(module.__file__, "rb") as f:
                said.update(hashlib.sha256(f.read()).digest())
    except (OSError, TypeError):
        return None
    return said.digest()


class Drawn:
    """path: the file, or None: nothing is kept."""

    def __init__(self, path):
        self.path, self.held, self.used, self.new = path, {}, {}, 0
        self.code = _code() if path else None
        if self.code:
            self.held = self._read()

    def _read(self):
        try:
            with open(self.path, "rb") as f:
                blob = f.read()
            if blob[:8] != MAGIC:
                return {}
            size, = struct.unpack_from("<I", blob, 8)
            at, held, view = 12 + size, {}, memoryview(blob)
            for key, length, crc in json.loads(blob[12:at]):
                held[key] = view[at:at + length], crc
                at += length
            return held if at == len(blob) else {}
        except (OSError, ValueError, TypeError, struct.error):
            return {}

    def get(self, file, how, make):
        """The bytes make() draws from file. how: all that make() goes by besides."""
        if not self.code:
            return make()
        with open(file, "rb") as f:
            source = hashlib.sha256(f.read()).digest()
        key = hashlib.sha256(self.code + source + repr(how).encode()).hexdigest()
        if key in self.used:
            return self.used[key]
        kept, crc = self.held.get(key, (None, 0))
        if kept is not None and zlib.crc32(kept) == crc:
            data = bytes(kept)
        else:
            data = make()
            self.new += 1
        self.used[key] = data
        return data

    def keep(self):
        """Writes the pictures asked for since the start, when one of them is new; what was not asked for goes."""
        if not self.code or not self.new:
            return
        listed = json.dumps([[key, len(data), zlib.crc32(data)] for key, data in self.used.items()]).encode()
        part = f"{self.path}.{os.getpid()}.part"
        try:
            with open(part, "wb") as f:
                f.write(MAGIC + struct.pack("<I", len(listed)) + listed)
                f.writelines(self.used.values())
            os.replace(part, self.path)
        except OSError:
            try:
                os.remove(part)
            except OSError:
                pass
