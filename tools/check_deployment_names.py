"""Investigate issue #7 using original records and native name-field drawing.

Runs the real GUI interpreter with a two-column fixture at the reported
coordinates. Text submission is modeled; this is not an emulator capture.
No game bytes, saves or release assets are changed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from check_graphics_build import directory, read_file
from check_intermission_layout import Intermission, text
from check_ui_labels import strings
import mips
import repack

ROOT = Path(__file__).resolve().parents[1]
HUMANS = [
    ('Goro Watari', 0x50, 0x22c),
    ('Retsu Ichijouji', 0x37, 0x21f),
    ('Dai Sawamura', 0x41, 0x225),
    ('Hayata', 0x82, 0x247),
    ('Akira Shinmei', 0x16, 0x213),
    ('Tsuyoshi Kaijo', 0x13, 0x212),
    ('Daita Oiwa', 0x19, 0x214),
    ('Kenji Asuka', 0x1f, 0x216),
    ('Muramatsu', 0x83, 0x248),
    ('Ide', 0x84, 0x249),
]
FORMS = [
    ('Gavan', 0x38, 'Retsu Ichijouji', 0x21f),
    ('Shaider', 0x42, 'Dai Sawamura', 0x225),
    ('Sanagiman', 0x51, 'Goro Watari', 0x22c),
    ('Inazuman', 0x52, 'Goro Watari', 0x22c),
    ('Inazuman Flash', 0x53, 'Goro Watari', 0x22c),
]


def draw(game, unit, pilot):
    # The first actor's current unit type and selected unit's pilot ID.
    game.cpu.mem_write(0x101568, bytes([unit]))
    game.cpu.mem_write(0x100e71, bytes([pilot - 0x200]))
    # Native unit-name and pilot-name commands, x=32/160, y=64.
    game.cpu.mem_write(0x145000, struct.pack('<5H', 0x1003, 0x4010,
                                           0x4003, 0x4050, 0xffff))
    game.call(0x8004da34, (0x80145000, 0, 0, 0))
    rows = [r for r in game.draws if r['kind'] == 'text']
    assert [(r['x'], r['y']) for r in rows] == [(32, 64), (160, 64)]
    return [r['codes'] for r in rows]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--version', default='0.9.9')
    args = p.parse_args()
    paths = [ROOT / 'Super Tokusatsu Taisen 2001 (Japan).bin',
             ROOT / ('work/output/STT2001_EN_v' + args.version + '.bin')]
    exes, databases = [], []
    for path in paths:
        d = directory(path)
        exes.append(read_file(path, d['SLPS_028.63']))
        databases.append(repack.dat_entries(read_file(path, d['MAPMAIN.DAT']))[2])
    unchanged_ranges = []
    for first, last in [(0x8004da34, 0x8004ecb0), (0x800aa944, 0x800aa9a0)]:
        a, b = [e[mips.off(first):mips.off(last)] for e in exes]
        assert a == b, 'Original GUI interpreter/deployment descriptors changed'
        unchanged_ranges.append(dict(start=hex(first), end_exclusive=hex(last),
                                     sha256=hashlib.sha256(a).hexdigest()))
    tables = [strings(db) for db in databases]
    games = [Intermission(exe, db) for exe, db in zip(exes, databases)]
    cases = []
    for name, unit, pilot in HUMANS:
        assert tables[0][unit] == tables[0][pilot], (name, 'Japanese records differ')
        assert text(tables[1][unit]) == text(tables[1][pilot]) == name
        for game, table in zip(games, tables):
            left, right = draw(game, unit, pilot)
            assert left == table[unit][:-1] and right == table[pilot][:-1]
            assert left == right
        cases.append(dict(unit_index=unit, pilot_index=pilot, left=name, right=name,
                          original_records_identical=True))
    forms = []
    for unit_name, unit, pilot_name, pilot in FORMS:
        assert tables[0][unit] != tables[0][pilot]
        assert text(tables[1][unit]) == unit_name and text(tables[1][pilot]) == pilot_name
        for game, table in zip(games, tables):
            left, right = draw(game, unit, pilot)
            assert left == table[unit][:-1] and right == table[pilot][:-1]
            assert left != right
        forms.append(dict(unit_index=unit, pilot_index=pilot,
                          left=unit_name, right=pilot_name))
    result = dict(version=args.version, issue=7, all_checks_passed=True,
                  conclusion='Original behavior: unit/current form on the left, character/pilot on the right.',
                  reported_human_cases=cases, alternate_form_fixtures=forms,
                  native_gui_interpreter_executed_on_both_discs=True,
                  original_code_ranges_preserved=unchanged_ranges,
                  field_fixture_coordinates=dict(left_x=32, right_x=160, y=64),
                  original_source='Japanese SLPS-02863 disc',
                  game_or_save_bytes_modified=False, emulator_verified=False,
                  scope='Native two-field interpreter fixture and original database comparison; not a complete deployment-screen emulator test.')
    dest = ROOT / ('work/output/STT2001_EN_v' + args.version + '_issue7_investigation.json')
    dest.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('PASS: 10 reported human pairs and 5 form/pilot pairs on both discs; original GUI code unchanged.')


if __name__ == '__main__':
    main()
