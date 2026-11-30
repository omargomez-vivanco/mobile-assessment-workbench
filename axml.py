"""Read Android's compiled XML element tree (AOSP ResourceTypes.h)."""

from functools import lru_cache
from struct import unpack_from
from xml.etree.ElementTree import Element

NO_INDEX = 0xFFFFFFFF


def parse(data):
    kind, start, end = unpack_from("<HHI", data)
    if kind != 3 or not 8 <= start <= end == len(data):
        raise ValueError("Invalid binary XML header")
    stack = []
    root = None
    string = None
    while start < end:
        kind, header, size = unpack_from("<HHI", data, start)
        if not 8 <= header <= size <= end - start:
            raise ValueError("Invalid binary XML chunk")
        chunk = memoryview(data)[start:start + size]
        if kind == 1:
            if string is not None:
                raise ValueError("Duplicate string pool")
            string = string_pool(chunk, header)
        if kind in (0x102, 0x103):
            if string is None or header < 16:
                raise ValueError("Invalid binary XML element")
            namespace, name = unpack_from("<II", chunk, header)
            tag = qualified(string(namespace), string(name))
            if kind == 0x102:
                if len(stack) >= 128:
                    raise ValueError("XML depth exceeded")
                node = Element(tag, attributes(chunk, header, string))
                if stack:
                    stack[-1].append(node)
                elif root is None:
                    root = node
                else:
                    raise ValueError("Multiple XML roots")
                stack.append(node)
            elif not stack or stack.pop().tag != tag:
                raise ValueError("Unbalanced binary XML")
        start += size
    if root is None or stack:
        raise ValueError("Incomplete binary XML")
    return root


def qualified(namespace, name):
    if not name:
        raise ValueError("Missing XML name")
    return "{" + namespace + "}" + name if namespace else name


def string_pool(chunk, header):
    count, styles, flags, base, style_base = unpack_from("<IIIII", chunk, 8)
    end = style_base or len(chunk)
    if not 28 <= header <= header + 4 * (count + styles) <= base <= end <= len(chunk):
        raise ValueError("Invalid string pool bounds")

    def length(position, wide):
        unit = 2 if wide else 1
        mask = 0x8000 if wide else 0x80
        stop = position + unit
        if stop > end:
            raise ValueError("Invalid string length")
        value = int.from_bytes(chunk[position:stop], "little")
        if value & mask:
            if stop + unit > end:
                raise ValueError("Invalid extended string length")
            value = ((value & (mask - 1)) * (mask * 2)
                     + int.from_bytes(chunk[stop:stop + unit], "little"))
            stop += unit
        return value, stop

    @lru_cache(maxsize=4096)
    def get(index):
        if index == NO_INDEX:
            return ""
        if index >= count:
            raise ValueError("Invalid string index")
        offset, = unpack_from("<I", chunk, header + 4 * index)
        utf8 = bool(flags & 0x100)
        count_units, position = length(base + offset, not utf8)
        if utf8:
            count_units, position = length(position, False)
        width = 1 if utf8 else 2
        stop = position + width * count_units
        if count_units > 4096 or stop + width > end or any(chunk[stop:stop + width]):
            raise ValueError("Invalid string bounds")
        return bytes(chunk[position:stop]).decode("utf-8" if utf8 else "utf-16le")

    return get


def attributes(chunk, header, string):
    offset, stride, count = unpack_from("<HHH", chunk, header + 8)
    start = header + offset
    if offset < 20 or stride < 20 or start + stride * count > len(chunk):
        raise ValueError("Invalid attribute bounds")
    result = {}
    for position in range(start, start + stride * count, stride):
        namespace, name, raw, value_size, _, kind, value = unpack_from(
            "<IIIHBBI", chunk, position)
        key = qualified(string(namespace), string(name))
        if value_size != 8 or key in result:
            raise ValueError("Invalid binary XML attribute")
        if raw != NO_INDEX:
            decoded = string(raw)
        elif kind == 3:
            decoded = string(value)
        elif kind == 0x12:
            decoded = "true" if value else "false"
        elif kind == 0x10:
            decoded = str(value)
        else:
            decoded = f"Unresolved typed value 0x{kind:02x}:0x{value:08x}"
        result[key] = decoded
    return result
