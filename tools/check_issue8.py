"""Reproduce battle-caption cache truncation and verify the lossless repair."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_LITTLE_ENDIAN
from unicorn.mips_const import UC_MIPS_REG_GP, UC_MIPS_REG_SP, UC_MIPS_REG_RA, UC_MIPS_REG_PC
import battle_text_cache as B
from check_graphics_build import directory, read_file, file_hash
from check_dialogue_layout import REVERSE, check_words
from check_intermission_layout import text
from check_issue6 import native_draw
from check_font_transition import packets
import insert
import mips
import repack
import title_footer

ROOT = Path(__file__).resolve().parents[1]


def rows(data):
    count = 0
    while struct.unpack_from('<I', data, B.BASE + count * 4)[0] >> 16 == 0x800e:
        count += 1
    result = []
    for pointer in struct.unpack_from('<%dI' % count, data, B.BASE):
        offset = pointer - B.ADDRESS
        assert offset >= count * 4
        words, end = [], offset
        while B.BASE + end + 2 <= len(data):
            w = struct.unpack_from('<H', data, B.BASE + end)[0]
            end += 2
            if w in (0xfffe, 0xfffd):
                result.append((words, w, offset, end))
                break
            words.append(w)
        else:
            raise AssertionError('Unterminated caption')
    return result


def header_body(words):
    if words and words[0] == 0xff33 and 0xff30 in words:
        end = words.index(0xff30)
        return words[1:end], words[end:]
    return [], words


def expanded(words):
    return ''.join(REVERSE[w] if w in REVERSE else '{%04X}' % w for w in words)


class Cache:
    """Execute the real capped loader and its two-frame memcpy worker."""
    GP = 0x170000

    def __init__(self, exe):
        self.cpu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 + UC_MODE_LITTLE_ENDIAN)
        self.cpu.mem_map(0, 0x200000)
        self.cpu.mem_write(0x10000, exe[0x800:])
        self.cpu.reg_write(UC_MIPS_REG_GP, 0x80170000)
        self.cpu.mem_write(0x120000, b'\xcc' * 0x4000)
        self.cpu.mem_write(0x124000, b'\xa5' * 64)

    def word(self, address):
        return struct.unpack('<I', self.cpu.mem_read(address, 4))[0]

    def run(self, address, end=0x80008000):
        self.cpu.reg_write(UC_MIPS_REG_SP, 0x801e0000)
        self.cpu.reg_write(UC_MIPS_REG_RA, end)
        self.cpu.emu_start(address, end, count=200000)
        assert self.cpu.reg_read(UC_MIPS_REG_PC) == end

    def load(self, entry, side):
        self.cpu.mem_write(0x1a0000, entry)
        self.cpu.mem_write(self.GP + 0x508, struct.pack('<I', len(entry) - B.BASE))
        self.cpu.mem_write(0xca826, bytes([side]))
        self.run(0x8004f870, 0x8004f8ac)
        destination = self.word(self.GP + 0x50c) & 0x1fffffff
        size = self.word(self.GP + 0x514)
        assert destination == (0x120000 if side else 0x122000)
        assert size == min(len(entry) - B.BASE, B.CAPACITY)
        for _ in range(3):
            if not self.cpu.mem_read(self.GP + 0x519, 1)[0]:
                break
            self.run(0x8005a814)
        assert not self.cpu.mem_read(self.GP + 0x519, 1)[0]
        assert bytes(self.cpu.mem_read(destination, size)) == entry[B.BASE:B.BASE + size]
        assert bytes(self.cpu.mem_read(0x124000, 64)) == b'\xa5' * 64
        return destination

    def caption(self, base, index):
        pointer = self.word(base + index * 4) - B.ADDRESS + base
        result = []
        while pointer + 2 <= 0x124000 and len(result) < 600:
            w = struct.unpack('<H', self.cpu.mem_read(pointer, 2))[0]
            pointer += 2
            if w in (0xfffe, 0xfffd):
                return result, w
            result.append(w)
        return result, None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--version', default='0.9.10')
    args = p.parse_args()
    out = ROOT / 'work/output'
    old, new = [out / ('STT2001_EN_v' + v + '.bin') for v in ('0.9.9', args.version)]
    od, nd = directory(old), directory(new)
    assert old.stat().st_size == new.stat().st_size and od.keys() == nd.keys()
    exe = read_file(new, nd['SLPS_028.63'])
    assert exe == read_file(old, od['SLPS_028.63'])
    before, after = [repack.dat_entries(read_file(f, d['BATTLE.DAT'])) for f, d in ((old, od), (new, nd))]
    records, headers, stats = [], set(), Counter()
    all_pointers = 0
    for i, (a, b) in enumerate(zip(before, after)):
        if not B.is_entry(a):
            assert a == b, ('Non-caption entry changed', i)
            continue
        old_rows, new_rows = rows(a), rows(b)
        assert len(old_rows) == len(new_rows)
        all_pointers += len(new_rows)
        assert max(r[3] for r in new_rows) <= B.CAPACITY, (i, 'cache overflow')
        for (ow, ot, _, _), (nw, nt, _, _) in zip(old_rows, new_rows):
            assert ot == nt and expanded(ow) == expanded(nw)
            oh, ob = header_body(ow)
            nh, nb = header_body(nw)
            assert ob == nb, (i, 'Body codes/timing changed')
            if oh != nh:
                headers.add((tuple(oh), tuple(nh)))
            check_words(nw, 'bquote', stats)
        expected, info = B.pack_entry(a, insert.EF)
        assert expected + bytes((-len(expected)) % 2048) == b
        if info:
            records.append(dict(entry=i, **info))
        else:
            assert a == b
    assert len(before) == len(after) and len(records) == 20
    assert max(r['after_bytes'] for r in records) == 8016
    # Use actual loaded buffers in both orientations. The old Sawa tail reads
    # the other side's caption memory; the fixed tail remains in its own cache.
    reproduced, native_cases = [], 0
    for record in records:
        i = record['entry']
        for side in (0, 1):
            cache = Cache(exe)
            other = cache.load(after[73], 1 - side)
            other_bytes = bytes(cache.cpu.mem_read(other, B.CAPACITY))
            base = cache.load(after[i], side)
            assert bytes(cache.cpu.mem_read(other, B.CAPACITY)) == other_bytes
            for index, (want, term, _, _) in enumerate(rows(after[i])):
                assert cache.caption(base, index) == (want, term), (i, side, index)
            native_cases += 1
        cache = Cache(exe)
        cache.load(after[73], 0)
        base = cache.load(before[i], 1)
        for index, (want, term, first, end) in enumerate(rows(before[i])):
            if end > B.CAPACITY and 'Captain Sawa' in text(want):
                got, got_term = cache.caption(base, index)
                assert (got, got_term) != (want, term)
                reproduced.append(dict(entry=i, pointer_index=index,
                                       start=first, end=end,
                                       expected=text(want), cached=text(got)[:160],
                                       reads_opponent_cache=first >= B.CAPACITY))
    assert reproduced and any(r['entry'] == 68 for r in reproduced)
    # The current renderer must expand the alternative speaker tokenization
    # into identical native glyph packets, including all positions and colours.
    mm = repack.dat_entries(read_file(new, nd['MAPMAIN.DAT']))
    sorter = 0x80000000 | ((struct.unpack_from('<I', exe, mips.off(0x800155f0))[0] & 0x3ffffff) << 2)
    for old_header, new_header in headers:
        gs = [native_draw(exe, mm[2], w)[0] for w in (old_header, new_header)]
        data = [packets(g, sorter) for g in gs]
        assert [d[j+4:j+40] for j in range(0, len(data[0]), 40) for d in [data[0]]] == [
            data[1][j+4:j+40] for j in range(0, len(data[1]), 40)]
    expected_map = {'MAPMAIN.DAT': read_file(old, od['MAPMAIN.DAT'])}
    title_footer.patch_files(expected_map, args.version)
    assert expected_map['MAPMAIN.DAT'] == read_file(new, nd['MAPMAIN.DAT'])
    assert title_footer.verify_disc(new, args.version)
    unchanged = []
    for name in nd.keys() - {'BATTLE.DAT', 'MAPMAIN.DAT', 'DUMMY.DAT'}:
        assert file_hash(old, od[name]) == file_hash(new, nd[name]), name
        unchanged.append(name)
    result = dict(version=args.version, baseline='0.9.9', issue=8,
                  all_checks_passed=True, compacted_entries=records,
                  all_caption_table_indices_checked=all_pointers,
                  cache_capacity=B.CAPACITY, maximum_packed_bytes=8016,
                  native_two_buffer_load_cases=native_cases,
                  native_copy_and_limit_executed=True,
                  original_sawa_corruption_reproduced=reproduced,
                  body_codes_and_controls_preserved=True,
                  speaker_packet_equivalence_cases=len(headers),
                  font_artwork_executable_gameplay_and_saves_unchanged=True,
                  caption_layout=dict(stats), unchanged_files=sorted(unchanged),
                  title_copies_verified=True, emulator_verified=False)
    (out / ('STT2001_EN_v' + args.version + '_issue8_verification.json')).write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('PASS: 20 packed overlays; %d caption indices; %d native two-buffer cases; %d identical speaker renders.' % (all_pointers, native_cases, len(headers)))


if __name__ == '__main__':
    main()
