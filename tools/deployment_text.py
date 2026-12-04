"""Keep the deployment menu inside the native 255-object text pool.

Use the existing stable word tokens for unit/pilot names and deployment
instructions. Each token still expands into the same individual glyphs at
draw time. Move the repeated level label into a single column heading.
Neither the font dictionary nor persisted name fields are changed.
"""
import struct

import efont
import mips
from runtime_balance import asm

INDICES = tuple(range(0x100)) + tuple(range(0x200, 0x300)) + (0xB62, 0xB63, 0xB66)
LEVEL_START, LEVEL_END = 0x80043AE4, 0x80043B0C
COUNTERS = (0x80043BBC, 0x80043CE8)


def compact(words, meta):
    encode = {**meta['encode'], **meta['encode_ex']}
    reverse = {v: k for k, v in encode.items()}
    result, run = [], []
    for word in words:
        if word in reverse:
            run.append(reverse[word])
        else:
            if run:
                result.extend(efont.encode_plain(''.join(run), encode))
                run = []
            result.append(word)
    if run:
        result.extend(efont.encode_plain(''.join(run), encode))
    return result


def patch_database(data, meta):
    assert meta.get('native_2x') and meta.get('stable_encoding')
    out = bytearray(data)
    shared = {}
    for index in INDICES:
        pointer = struct.unpack_from('<H', data, index * 2)[0]
        words = []
        while True:
            word = struct.unpack_from('<H', data, pointer)[0]
            pointer += 2
            words.append(word)
            if word in (0xFFFD, 0xFFFE):
                break
        packed = compact(words, meta)
        if packed == words:
            continue
        assert len(packed) <= len(words)
        key = tuple(packed)
        if key not in shared:
            shared[key] = len(out)
            out.extend(struct.pack('<%dH' % len(packed), *packed))
        struct.pack_into('<H', out, index * 2, shared[key])
    out.extend(bytes((-len(out)) % 4))
    assert len(out) <= 0xD000, 'Deployment database exceeds native 52 KiB bank'
    return bytes(out)


def patch_exe(exe):
    # The first row is group 10. The preceding pilot-name draw has already
    # supplied s5 (priority) at sp+20; the database resolver preserves it.
    # The conditional call is BLTZAL t0,0x8004a954 (Keystone does not accept
    # that mnemonic with an absolute target). Its delay slot sets color 0;
    # the following move resets the group for the numeric level drawer.
    old = asm('''jal 0x8003c578
    addiu $a0,$zero,0xaf5
    addu $a0,$s0,$zero
    addiu $a1,$zero,0x104
    lh $a2,0x4b6($gp)
    addu $a3,$zero,$zero
    sw $v0,0x10($sp)
    jal 0x8004a954
    sw $s5,0x14($sp)
    addu $a0,$s0,$zero''', LEVEL_START)
    new = asm('''jal 0x8003c578
    addiu $a0,$zero,0xaf5
    addu $a0,$s0,$zero
    addiu $a1,$zero,0x104
    addiu $a2,$zero,48
    addiu $t0,$s0,-11
    sw $v0,0x10($sp)
    .word 0x05101b94
    move $a3,$zero
    addu $a0,$s0,$zero''', LEVEL_START)
    start, end = mips.off(LEVEL_START), mips.off(LEVEL_END)
    assert len(new) == len(old) == end - start
    assert exe[start:end] == old, 'Unexpected deployment level-label caller'
    out = bytearray(exe[:start] + new + exe[end:])
    # The original two-character Japanese label ended before x=264. The
    # English "Left:  " reaches x=280; align its count with the level values.
    for address in COUNTERS:
        offset = mips.off(address)
        assert struct.unpack_from('<I', out, offset)[0] == 0x24050108
        struct.pack_into('<I', out, offset, 0x2405011C)
    return bytes(out)
