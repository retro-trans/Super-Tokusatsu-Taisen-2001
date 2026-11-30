"""Fit translated battle captions into the game's two fixed 8 KiB caches.

The loader clamps each copy at 0x2000 and the next battle-state area starts
at 0x80124000. Share identical complete strings and use existing extended
font tokens in speaker names; preserve every body code and table index.
"""
import struct

import dump_script as D
import efont

BASE = 0x8434
CAPACITY = 0x2000
ADDRESS = 0x800e0000


def is_entry(data):
    return (len(data) > BASE + 4 and data[:4] == b'\x10\0\0\0'
            and struct.unpack_from('<I', data, BASE)[0] >> 16 == 0x800e)


def used_bytes(data):
    rows = D.overlay_strings(data, BASE)
    return rows[-1][0] + 2 * (len(rows[-1][1]) + 1) - BASE


def pack_entry(data, meta):
    if not is_entry(data):
        return data, None
    before = used_bytes(data)
    if before <= CAPACITY:
        return data, None
    assert meta.get('native_2x') and meta.get('stable_encoding'), 'Extended speaker tokens need the native token renderer'
    encode = {**meta['encode'], **meta['encode_ex']}
    reverse = {v: k for k, v in encode.items()}
    count = 0
    while struct.unpack_from('<I', data, BASE + count * 4)[0] >> 16 == 0x800e:
        count += 1
    pointers = struct.unpack_from('<%dI' % count, data, BASE)
    body = bytearray()
    remap, shared = {}, {}
    rows = D.overlay_strings(data, BASE)
    for offset, words, term in rows:
        words = list(words)
        if words and words[0] == 0xff33 and 0xff30 in words:
            end = words.index(0xff30)
            if all(w in reverse for w in words[1:end]):
                name = ''.join(reverse[w] for w in words[1:end])
                words = [0xff33] + efont.encode_plain(name, encode) + words[end:]
        key = tuple(words) + (term,)
        if key not in shared:
            shared[key] = count * 4 + len(body)
            body += struct.pack('<%dH' % len(key), *key)
        remap[offset - BASE] = shared[key]
    table = [ADDRESS + remap[p - ADDRESS] for p in pointers]
    payload = struct.pack('<%dI' % count, *table) + body
    payload += bytes((-len(payload)) % 4)
    assert len(payload) <= CAPACITY, 'Battle captions exceed the native cache after lossless packing: %d > %d' % (len(payload), CAPACITY)
    result = data[:BASE] + payload
    return result, dict(before_bytes=before, after_bytes=len(payload),
                        capacity=CAPACITY, pointer_count=count,
                        before_strings=len(rows), after_strings=len(shared),
                        body_codes_preserved=True, original_font_tokens_only=True)
