"""Reproduce issue #10 from supplied RAM and execute native deployment redraws.

Use --ram with the extracted 2 MiB RAM image from the issue's v0.9.1 state.
The fixture retains its gameplay data while applying only executable deltas
and replacing the database. Controller, generic engine registration and
window geometry are modeled; text allocation and GPU packets execute natively.
This is not a complete emulator run or a save-state conversion utility.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from unicorn.mips_const import UC_MIPS_REG_PC

import deployment_text as fix
import insert
import mips
import native_font2x
import repack
import texpack
from check_dialogue_layout import REVERSE, width
from check_difficulty_render import Sprites
from check_font_transition import render
from check_graphics_build import directory, read_file
from check_intermission_layout import text
from check_native_font2x import init, GPU, OT, SPRITE
from check_ui_labels import strings
from runtime_balance import asm

ROOT = Path(__file__).resolve().parents[1]
MASK = 0x1FFFFFFF
OWNER, COUNTER, POOL = 0xC6A88, 0xC6688, 0xC6C10


class Deployment(Sprites):
    def __init__(self, exe, db, ram, source):
        self.exhaustions = []
        super().__init__(exe, db)
        state = bytearray(ram)
        assert len(state) == 0x200000
        assert len(exe) == len(source)
        for i, (before, after) in enumerate(zip(source[0x800:], exe[0x800:])):
            if before != after:
                address = 0x10000 + i
                # Do not silently overwrite serialized mutable state.
                assert state[address] == before, hex(address)
                state[address] = after
        self.cpu.mem_write(0, bytes(state))
        self.cpu.mem_write(0xF3000, db)
        # The map renderer needs a running GPU/frame loop. It is independent
        # of the deployment text transaction and is omitted in this fixture.
        self.put(0x800BD560, 0, '<I')

    def hook(self, cpu, address, size, unused):
        if address in (0x8003C578, 0x8004CCF0, 0x8004CA68, 0x8004CAD8):
            return  # Execute the real database lookup and numeric drawer.
        if address == 0x8004BE94 and 255 not in bytes(cpu.mem_read(OWNER, 255)):
            self.exhaustions.append(hex(cpu.reg_read(UC_MIPS_REG_PC)))
        return super().hook(cpu, address, size, unused)

    def reset_pool(self):
        self.cpu.mem_write(0xC6588, bytes(256))
        self.cpu.mem_write(COUNTER, bytes(1024))
        self.cpu.mem_write(OWNER, bytes([255]) * 256)
        self.cpu.mem_write(POOL, bytes(255 * 36))
        self.put(0x800BD580, 0, '<I')
        self.requests = []
        self.exhaustions = []

    def used(self):
        return sum(x != 255 for x in self.cpu.mem_read(OWNER, 255))

    def letters(self, group, x_min=0, x_max=320, y=None):
        output = []
        for item in self.live(group):
            if not x_min <= item['x'] < x_max or (y is not None and item['y'] != y):
                continue
            address = POOL + item['slot'] * 36
            if self.get(address + 0x1A, '<H') == native_font2x.MAGIC:
                output.append(REVERSE[self.get(address + 0x18, '<H')])
        return ''.join(output)

    def deployment(self, page=0, popup=True, reset=True):
        if reset:
            self.reset_pool()
        self.put(0x800C64D0, page)
        self.put(0x800BD578, 12, '<I')
        self.put(0x800BD499, 255 if popup else 0, '<B')
        self.call(0x80042EA0, ())
        assert self.get(0x800BD578, '<I') == 14


def packets(game, sorter, groups, english_only=False):
    init(game.cpu)
    for group in groups:
        for item in game.live(group):
            if english_only:
                address = POOL + item['slot'] * 36
                if (game.get(address + 0x1A, '<H') != native_font2x.MAGIC
                        or game.get(address + 0x18, '<H') not in REVERSE):
                    continue
            game.call(sorter, (SPRITE + item['slot'] * 36, OT, 3))
    size = game.get(0x800D3DF0, '<I') - GPU
    assert size % 40 == 0
    return bytes(game.cpu.mem_read(GPU & MASK, size))


def name(game, words):
    # Expand the same four persisted protagonist name fields as the native
    # raw text drawer. Color controls do not consume sprite objects.
    result = ''
    base = game.get(0x800BD350, '<I') & MASK
    fields = {0xFF01: 0x24E, 0xFF02: 0x272, 0xFF03: 0x260, 0xFF04: 0x27E}
    for w in words:
        if w in fields:
            result += text(game.read_words(base + fields[w]))
        elif w == 0xFF05:
            break
        elif w < 0xFF00:
            result += REVERSE[w]
    return result


def check_rows(game, rows, page, order, popup=True):
    expected = []
    base = game.get(0x800BD350, '<I') & MASK
    for row, actor in enumerate(order[page * 10:page * 10 + 10]):
        address = base + 0x1568 + actor * 50
        unit = game.get(address, '<B')
        pilot_slot = game.get(address + 9, '<B')
        pilot = game.get(base + 0xE71 + pilot_slot * 18, '<B') + 0x200
        left, right = name(game, rows[unit]), name(game, rows[pilot])
        y = 64 + row * 16
        assert game.letters(10 + row, 32, 156, y) == left, (actor, 'unit', left)
        assert game.letters(10 + row, 156, 260, y) == right, (actor, 'pilot', right)
        assert not game.letters(10 + row, 260, 284, y), 'Repeated level label remains'
        # Native numeric levels retain their original leading-blank behavior.
        digits = [s for s in game.live(10 + row) if s['y'] == y and s['x'] >= 284]
        level = game.get(0x80120100 + page * 10 + row, '<B')
        assert len(digits) == len(str(level)), (actor, level, digits)
        expected.append(dict(actor=actor, unit=left, pilot=right))
    assert game.letters(10, 260, 284, 48) == 'Lv.'
    assert game.letters(30) == ('Select units to sortie.' if popup else '')
    assert game.letters(20, 0, 248, 24) == 'Select Units'
    label_end = max(s['x'] + s['width'] for s in game.live(20) if s['y'] == 24 and s['x'] >= 248)
    count = game.live(22)
    assert count and min(s['x'] for s in count) >= label_end + 4
    assert max(s['x'] + s['width'] for s in count) <= 300
    assert not game.exhaustions
    return expected


def live_page_checks(game, rows, order):
    """Use actual page inputs and retained ownership, without pool resets."""
    game.deployment(0)
    game.call(0x8004BF8C, (30,))
    game.put(0x800BD499, 0, '<B')
    game.put(0x800BD578, 15, '<I')
    cases = []
    for key, expected_page in ([(0x2000, p) for p in (1, 2, 3)]
                               + [(0x8000, p) for p in (2, 1, 0)]) * 3:
        game.pressed = game.held = key
        game.call(0x80042EA0, ())
        page = game.get(0x800C64D0)
        assert page == expected_page
        cases.append(dict(kind='native page input', page=page, used=game.used(),
                          names=check_rows(game, rows, page, order, popup=False)))
    game.pressed = game.held = 0
    for shift in range(34):
        sequence = order[shift:] + order[:shift]
        if shift % 2:
            sequence.reverse()
        game.cpu.mem_write(0x120080, bytes(sequence))
        game.put(0x800BD578, 13, '<I')
        game.call(0x80042EA0, ())
        cases.append(dict(kind='retained roster redraw', shift=shift, used=game.used(),
                          names=check_rows(game, rows, 0, sequence, popup=False)))
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', default='0.9.12')
    parser.add_argument('--ram', type=Path, required=True)
    args = parser.parse_args()
    out = ROOT / 'work/output'

    def load(version):
        path = out / ('STT2001_EN_v' + version + '.bin')
        files = directory(path)
        return read_file(path, files['SLPS_028.63']), repack.dat_entries(read_file(path, files['MAPMAIN.DAT']))

    source, _ = load('0.9.1')
    before, old_mm = load('0.9.11')
    after, new_mm = load(args.version)
    ram = args.ram.read_bytes()
    assert after == fix.patch_exe(before), 'Unrelated executable bytes changed'
    a, b = strings(old_mm[2]), strings(new_mm[2])
    changed = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    assert len(a) == len(b) and set(changed) <= set(fix.INDICES)
    for i, (x, y) in enumerate(zip(a, b)):
        assert [REVERSE.get(w, w) for w in x if w >= 0xFF00] == [REVERSE.get(w, w) for w in y if w >= 0xFF00]
        assert text(x) == text(y), i
        assert sum(width(w) for w in x if w < 0xFF00) == sum(width(w) for w in y if w < 0xFF00), i
    # DAT entries include sector padding. Compare logical pointer rows;
    # appending to an already padded historical entry changes offsets only.
    assert b == strings(fix.patch_database(old_mm[2], insert.EF))
    import cm
    assert strings(cm.blocks(new_mm[24])[1]) == strings(fix.patch_database(cm.blocks(old_mm[24])[1], insert.EF))

    bad = Deployment(before, old_mm[2], ram, source)
    assert bad.used() == 253
    first_owner = bad.get(OWNER, '<B')
    first_letter = REVERSE[bad.get(POOL + 0x18, '<H')]
    bad.call(0x8003030C, (0, 30, 0xB66, 1))
    assert bad.letters(30) == 'Sel', bad.letters(30)
    assert bad.used() == 255 and bad.exhaustions
    assert first_owner == 18 and first_letter == 'M'
    assert bad.get(OWNER, '<B') == first_owner
    assert REVERSE[bad.get(POOL + 0x18, '<H')] == '.'
    assert (bad.get(POOL + 4), bad.get(POOL + 6)) == (172, 120)

    game = Deployment(after, new_mm[2], ram, source)
    order = list(ram[0x120080:0x120080 + 34])
    cases = []
    for page in range(4):
        game.deployment(page)
        cases.append(dict(kind='reported roster', page=page, used=game.used(),
                          names=check_rows(game, b, page, order)))
    live_cases = live_page_checks(Deployment(after, new_mm[2], ram, source), b, order)
    # Rotate all 34 actors through the first/fourth/last positions, and
    # exercise descending order, including Hirata and both protagonists.
    for shift in range(34):
        sequence = order[shift:] + order[:shift]
        if shift % 2:
            sequence.reverse()
        game.cpu.mem_write(0x120080, bytes(sequence))
        try:
            game.deployment(0)
        except Exception as error:
            raise AssertionError(('rotated roster', shift, hex(game.cpu.reg_read(UC_MIPS_REG_PC)))) from error
        cases.append(dict(kind='rotated/reversed roster', shift=shift, used=game.used(),
                          names=check_rows(game, b, 0, sequence)))

    # Repeated native redraw/finalize transactions reuse ownership instead
    # of accumulating objects. Close the popup with the native finalizer.
    game.cpu.mem_write(0x120080, bytes(order))
    game.deployment(0)
    for cycle in range(20):
        for group in list(range(10, 24)) + [30]:
            game.call(0x8004BF8C, (group,))
        game.requests = []
        game.exhaustions = []
        game.deployment(cycle % 4, reset=False)
        check_rows(game, b, cycle % 4, order)

    # Put the ten longest matching human names from the complete database
    # into valid native actor/pilot records with two-digit levels.
    names = {text(ws): i for i, ws in enumerate(b[:256]) if text(ws)}
    candidates = [(len([w for w in ws if w < 0xFF00]), text(ws), i)
                  for i, ws in enumerate(b[0x200:0x280], 0x200)
                  if text(ws) and text(ws) in names and all(w < 0xFF00 or w in (0xFFFE, 0xFFFD) for w in ws)]
    longest = sorted(candidates, reverse=True)[:10]
    base = game.get(0x800BD350, '<I') & MASK
    for row, (_, label, pilot) in enumerate(longest):
        actor = order[row]
        address = base + 0x1568 + actor * 50
        game.put(address, names[label], '<B')
        game.put(address + 9, row, '<B')
        game.put(base + 0xE71 + row * 18, pilot - 0x200, '<B')
    game.deployment(0)
    stress = dict(kind='ten longest default human names', used=game.used(),
                  names=check_rows(game, b, 0, order))
    # Execute the separate live-update caller too, with both digit widths.
    counter_cases = []
    for value in (0, 1, 9, 10, 99):
        game.put(0x800BD8E0, value + game.get(0x800C64D8))
        game.put(0x800BD578, 15, '<I')
        game.call(0x80042EA0, ())
        count = game.live(22)
        assert len(count) == len(str(value))
        assert min(s['x'] for s in count) >= 284
        assert max(s['x'] + s['width'] for s in count) == 300
        assert not game.exhaustions
        counter_cases.append(dict(value=value, used=game.used(), positions=[s['x'] for s in count]))

    # Compare actual GPU glyph packets for changed names and the prompt.
    sorter = 0x80000000 | ((struct.unpack_from('<I', after, mips.off(0x800155F0))[0] & 0x3FFFFFF) << 2)
    reference = Deployment(before, old_mm[2], ram, source)
    candidate = Deployment(after, new_mm[2], ram, source)
    stub = 0x80142000
    code = asm('''addiu $sp,$sp,-32
    sw $ra,28($sp)
    lui $t0,0x8014
    ori $t0,$t0,0x4000
    sw $t0,16($sp)
    sw $zero,20($sp)
    move $a0,$zero
    addiu $a1,$zero,32
    addiu $a2,$zero,64
    jal 0x8004a954
    move $a3,$zero
    jal 0x8004bf8c
    move $a0,$zero
    lw $ra,28($sp)
    addiu $sp,$sp,32
    jr $ra
    nop''', stub)
    pixel_cases = [0xB62, 0xB63, 0xB66] + [i for i in changed if i < 0x100 and text(b[i]) in {r['pilot'] for c in cases for r in c['names']}]
    for index in pixel_cases:
        draws = []
        for machine, table in [(reference, a), (candidate, b)]:
            machine.reset_pool()
            machine.cpu.mem_write(stub & MASK, code)
            machine.cpu.mem_write(0x144000, struct.pack('<%dH' % len(table[index]), *table[index]))
            machine.call(stub, ())
            raw = packets(machine, sorter, [0])
            draws.append([raw[i + 4:i + 40] for i in range(0, len(raw), 40)])
        assert draws[0] == draws[1], ('Glyph packets differ', index)

    # Schematic reconstructed from native packets, without pretending to be
    # an emulator screenshot. Use a fresh copy of the reported first page.
    preview = Deployment(after, new_mm[2], ram, source)
    preview.deployment(0)
    raw = packets(preview, sorter, list(range(10, 24)) + [30], english_only=True)
    image = render(raw, native_font2x.assets()[0], texpack.tim_parts(new_mm[7])[3], dialogue_panel=False)
    # Numeric sprites deliberately use the original font path. Reconstruct
    # them from their retained native UV/CLUT values alongside the FT4 text.
    pixels, _ = insert.tim_pixels(new_mm[7])
    palette = texpack.tim_parts(new_mm[7])[3]
    for group in list(range(10, 24)) + [30]:
        for item in preview.live(group):
            address = POOL + item['slot'] * 36
            if (preview.get(address + 0x1A, '<H') == native_font2x.MAGIC
                    and preview.get(address + 0x18, '<H') in REVERSE):
                continue
            page, layer = item['tpage'] - 0x1C, item['clut'] & 1
            for yy in range(item['height']):
                for xx in range(item['width']):
                    x, y = item['x'] + xx, item['y'] + yy
                    if not (0 <= x < 320 and 0 <= y < 240):
                        continue
                    level = int(pixels[item['v'] + yy, page * 256 + item['u'] + xx]) >> (layer * 2) & 3
                    if level:
                        color = palette[(item['clut'] - 0xF0) * 16 + level * (4 if layer else 1)]
                        image.putpixel((x, y), texpack.c15(int(color)))
    image_path = ROOT / ('work/ui/issues/deployment-v' + args.version + '.png')
    image.resize((960, 720)).save(image_path)
    result = dict(version=args.version, issue=10, all_checks_passed=True,
                  source_ram_sha256=hashlib.sha256(ram).hexdigest(),
                  captured_objects=253, native_capacity=255,
                  old_prompt_reproduced='Sel', changed_database_rows=len(changed),
                  first_name_sprite_overwritten_by_old_allocator=dict(group=first_owner, before=first_letter, after='.', x=172, y=120),
                  dictionary_and_persisted_name_codes_unchanged=True,
                  pixel_identical_cases=len(pixel_cases), native_redraw_cycles=20,
                  roster_cases=cases, stress_case=stress,
                  live_page_and_retained_redraw_cases=live_cases,
                  native_counter_update_cases=counter_cases,
                  preview=str(image_path.relative_to(ROOT)).replace('\\', '/'),
                  emulator_verified=False,
                  scope='Native deployment state handler, numeric allocation, retained text ownership and English GPU packet fixtures; map rendering omitted, window/controller/engine registration modeled. Historical save state not converted.')
    target = out / ('STT2001_EN_v' + args.version + '_issue10_verification.json')
    target.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('PASS: Sel reproduced at 255/255; %d roster cases, 20 redraw cycles, %d identical glyph renders; stress %d/255.' % (len(cases), len(pixel_cases), stress['used']))


if __name__ == '__main__':
    main()
