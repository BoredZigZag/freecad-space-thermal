# SPDX-License-Identifier: MIT OR Apache-2.0
"""Strict UTF-8 JSON reader for binary streams and immutable buffer views."""
import json
import math
import re

BLOCK = 64 * 1024
TOKEN_LIMIT = 1 << 20
VALUE_LIMIT = 8 << 20
SPACE = re.compile(rb"[ \r\n\t]*")
STRING_EVENT = re.compile(rb'["\x5c\x00-\x1f]')
END_ATOM = re.compile(rb'[ \r\n\t,}\]]')
NUMBER = re.compile(rb'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?')
LITERALS = {b"true": True, b"false": False, b"null": None}


class Reader:
    def __init__(self, source, limit):
        if hasattr(source, "read") and not hasattr(source, "__len__"):
            self.read = source.read
        else:
            if len(source) > limit:
                raise ValueError
            # mmap also exposes read(). Use slices to avoid sharing the cursor.
            self.read = lambda n: bytes(source[limit-self.left:limit-self.left+n])
        self.left = limit
        self.block = b""
        self.pos = self.values = 0
        self.eof = False

    def more(self):
        if self.pos < len(self.block):
            return True
        if self.eof:
            return False
        count = min(BLOCK, self.left+1)
        self.block = self.read(count)
        if not isinstance(self.block, bytes) or len(self.block) > count:
            raise ValueError
        self.left -= len(self.block)
        if self.left < 0:
            raise ValueError
        self.pos = 0
        self.eof = not self.block
        return not self.eof

    def peek(self):
        while self.more():
            self.pos = SPACE.match(self.block, self.pos).end()
            if self.pos < len(self.block):
                return self.block[self.pos]
        return None

    def string(self):
        token = bytearray(b'"')
        self.pos += 1
        while self.more():
            found = STRING_EVENT.search(self.block, self.pos)
            end = found.end() if found else len(self.block)
            token.extend(self.block[self.pos:end])
            self.pos = end
            if len(token) > TOKEN_LIMIT + 2:
                raise ValueError
            if not found:
                continue
            if token[-1] == 34:
                value = json.loads(token.decode("utf-8"))
                value.encode("utf-8")  # Reject unpaired escaped surrogates.
                return value
            if token[-1] != 92 or not self.more():
                raise ValueError
            token.append(self.block[self.pos])
            self.pos += 1
        raise ValueError

    def atom(self):
        token = bytearray()
        while self.more():
            found = END_ATOM.search(self.block, self.pos)
            end = found.start() if found else len(self.block)
            token.extend(self.block[self.pos:end])
            self.pos = end
            if len(token) > TOKEN_LIMIT:
                raise ValueError
            if found:
                break
        token = bytes(token)
        if token in LITERALS:
            return LITERALS[token]
        if not NUMBER.fullmatch(token):
            raise ValueError
        number = float(token)
        if not math.isfinite(number) or number == 0 and re.search(rb'[1-9]', token.lower().split(b'e')[0]):
            raise ValueError
        return number

    def value(self, depth=0):
        self.values += 1
        if depth > 64 or self.values > VALUE_LIMIT:
            raise ValueError
        c = self.peek()
        if c == 34:
            return self.string()
        if c not in (123, 91):  # object or array
            return self.atom()
        obj = c == 123
        result, close = ({}, 125) if obj else ([], 93)
        self.pos += 1
        if self.peek() == close:
            self.pos += 1
            return result
        while True:
            if obj:
                if self.peek() != 34:
                    raise ValueError
                key = self.string()
                if key in result or self.peek() != 58:
                    raise ValueError
                self.pos += 1
                result[key] = self.value(depth+1)
            else:
                result.append(self.value(depth+1))
            sep = self.peek()
            self.pos += 1
            if sep == close:
                return result
            if sep != 44:
                raise ValueError

    def parse(self):
        value = self.value()
        if self.peek() is not None:
            raise ValueError
        return value
