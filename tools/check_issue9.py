"""Check the actual Lab confirmation renderer and its appended suffixes."""
import argparse
import json
from pathlib import Path
import struct

import cm
from check_difficulty_render import Sprites
from check_graphics_build import directory, read_file
from check_intermission_layout import text
from check_native_font2x import init, GPU, OT, SPRITE
from check_ui_labels import strings
import insert
import mips
import native_font2x
import repack
import title_footer

ROOT = Path(__file__).resolve().parents[1]
SUFFIXES = {0xc42: ' assigned.', 0xc43: ' withdrawn.',
            0xc44: ' to develop.', 0xc45: ' to produce.'}


def draw(game, kind, index):
    game.requests = []
    game.cpu.mem_write(0x145000, struct.pack('<H', index))
    game.call(0x80065eac, (kind, 0x80145000))
    assert len(game.requests) == 2
    a, b = game.requests
    assert a['group'] == b['group'] == 21
    assert a['x'] == 64 and a['y'] == b['y'] == 102
    return a, b


def glyphs(game, sorter):
    # Execute the actual font sorter for the live confirmation group.
    init(game.cpu)
    for item in game.live(21):
        game.call(sorter, (SPRITE + item['slot'] * 36, OT, 3))
    raw = bytes(game.cpu.mem_read(GPU & 0x1fffffff,
                                game.get(0x800d3df0, '<I') - GPU))
    assert len(raw) % 40 == 0
    meta = insert.EF
    descriptors = native_font2x.assets()[1]
    reverse = {(descriptors[2*i], descriptors[2*i+1] & 0xe0): ch
               for i, ch in enumerate(meta['uni'])}
    result = []
    for i in range(0, len(raw), 40):
        p = raw[i:i+40]
        ch = reverse[tuple(p[12:14])]
        x, y = struct.unpack_from('<hh', p, 8)
        right = struct.unpack_from('<h', p, 16)[0]
        result.append(dict(char=ch, x=x, y=y, width=right-x))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', default='0.9.11')
    args = parser.parse_args()
    out = ROOT / 'work/output'
    old, new = [out / ('STT2001_EN_v' + v + '.bin') for v in ('0.9.10', args.version)]
    od, nd = directory(old), directory(new)
    assert od == nd and old.stat().st_size == new.stat().st_size
    exe = read_file(new, nd['SLPS_028.63'])
    assert exe == read_file(old, od['SLPS_028.63'])
    before, after = [repack.dat_entries(read_file(p, d['MAPMAIN.DAT']))
                     for p, d in ((old, od), (new, nd))]
    changed_rows = []
    for a, b in ((before[2], after[2]), (cm.blocks(before[24])[1], cm.blocks(after[24])[1])):
        aa, bb = strings(a), strings(b)
        assert len(aa) == len(bb)
        changed = [i for i, (x, y) in enumerate(zip(aa, bb)) if x != y]
        assert changed == sorted(SUFFIXES), changed
        assert all(text(bb[i]) == s and text(aa[i]) == s[1:]
                   for i, s in SUFFIXES.items())
        changed_rows.append(changed)
    old_blocks, new_blocks = [insert.cm_blocks_raw(mm[24]) for mm in (before, after)]
    assert len(old_blocks) == len(new_blocks)
    assert all(a[1] == b[1] for i, (a, b) in enumerate(zip(old_blocks, new_blocks)) if i != 1)
    expected = {'MAPMAIN.DAT': read_file(old, od['MAPMAIN.DAT'])}
    title_footer.patch_files(expected, args.version)
    expected_parts = repack.dat_entries(expected['MAPMAIN.DAT'])
    expected_parts[2], expected_parts[24] = after[2], after[24]
    assert repack.dat_pack(expected_parts) == read_file(new, nd['MAPMAIN.DAT'])
    assert title_footer.verify_disc(new, args.version)
    old_game, game = [Sprites(exe, mm[2]) for mm in (before, after)]
    sorter = 0x80000000 | ((struct.unpack_from('<I', exe, mips.off(0x800155f0))[0] & 0x3ffffff) << 2)
    # Reproduce the exact report, then inspect the expanded native packets.
    old_name, old_suffix = draw(old_game, 6, 3)
    assert text(old_name['codes']) + text(old_suffix['codes']) == 'Dr. Saharaassigned.'
    old_pixels = glyphs(old_game, sorter)
    name, suffix = draw(game, 6, 3)
    pixels = glyphs(game, sorter)
    old_join = old_pixels[len('Dr. Sahara')]
    join, first = pixels[len('Dr. Sahara'):len('Dr. Sahara')+2]
    assert old_join['char'] == first['char'] == 'a'
    assert join['char'] == ' ' and join['width'] == insert.EF['widths'][' ']
    assert first['x'] == old_join['x'] + join['width']
    assert ''.join(p['char'] for p in pixels) == 'Dr. Sahara assigned.'
    examples = []
    cases, maximum_right = 0, 0
    state = bytes(game.cpu.mem_read(0x100000, 0x45a0))
    for kind, base, count, label in [(6, 0xa0e, 21, 0xc42), (9, 0xa0e, 21, 0xc43),
                                    (4, 0x9de, 48, 0xc44), (5, 0x9de, 48, 0xc44),
                                    (12, 0x9de, 48, 0xc45), (13, 0x9de, 48, 0xc45)]:
        for index in range(count):
            name, suffix = draw(game, kind, index)
            assert name['codes'] == strings(after[2])[base + index][:-1]
            assert text(suffix['codes']) == SUFFIXES[label]
            live = game.live(21)
            right = max(r['x'] + r['width'] for r in live)
            assert right <= 256 and all(r['y'] == 102 for r in live)
            assert bytes(game.cpu.mem_read(0x100000, 0x45a0)) == state
            maximum_right = max(maximum_right, right)
            cases += 1
            if kind in (6, 9) and index == 3:
                examples.append(text(name['codes']) + text(suffix['codes']))
    excluded = sorted((nd[n]['lba'] * 2352,
                       (nd[n]['lba'] + (nd[n]['size']+2047)//2048) * 2352)
                      for n in ('MAPMAIN.DAT',))
    with old.open('rb') as a, new.open('rb') as b:
        cursor = 0
        for first, last in excluded + [(new.stat().st_size, new.stat().st_size)]:
            a.seek(cursor)
            b.seek(cursor)
            while cursor < first:
                size = min(8*1024*1024, first-cursor)
                assert a.read(size) == b.read(size), cursor
                cursor += size
            cursor = last
    result = dict(version=args.version, baseline='0.9.10', issue=9, all_checks_passed=True,
                  changed_database_indices=changed_rows, changed_suffixes=SUFFIXES,
                  old_join_reproduced='Dr. Saharaassigned.', corrected_join='Dr. Sahara assigned.',
                  native_visible_gap_pixels=join['width'], native_confirmation_cases=cases,
                  scientists_checked=21, catalog_names_checked=48, maximum_right=maximum_right,
                  content_right_limit=256, examples=examples,
                  native_confirmation_and_font_sorter_executed=True,
                  scientist_names_costs_and_saved_state_preserved=True,
                  compressed_database_copy_verified=True,
                  all_other_raw_disc_bytes_identical=True,
                  issue8_fix_preserved=True, title_copies_verified=True, emulator_verified=False)
    (out / ('STT2001_EN_v' + args.version + '_issue9_verification.json')).write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('PASS: old join reproduced; native 3px separator; %d confirmation cases fit; unrelated disc bytes unchanged.' % cases)


if __name__ == '__main__':
    main()
