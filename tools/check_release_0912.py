"""Bind retained font/art audits to the complete v0.9.12 deployment delta."""
import json
import struct

import cm
import deployment_text
import insert
import repack
import title_footer
from check_graphics_build import directory, read_file, file_hash
from check_maintenance_release import ROOT, OUT, digest
from check_ui_labels import strings


def packed_database(before, after):
    old, new = strings(before), strings(after)
    changed = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
    assert changed and set(changed) <= set(deployment_text.INDICES)
    # DAT sectors and compressed blocks have different padding. The first
    # redirected row identifies the original unpadded database length.
    boundary = min(struct.unpack_from('<H', after, i * 2)[0] for i in changed)
    assert not any(before[boundary:]), 'Nonzero original database tail'
    expected = deployment_text.patch_database(before[:boundary], insert.EF)
    assert after == expected + bytes(len(after) - len(expected))


def main():
    old, new = [OUT / ('STT2001_EN_v' + v + '.bin') for v in ('0.9.11', '0.9.12')]
    previous = json.loads((OUT / 'release-v0.9.11/MAINTENANCE-VERIFICATION.json').read_text(encoding='utf-8'))
    assert previous['all_checks_passed'] and previous['all_native_changes_checked']
    assert digest(old) == previous['target_sha256'] == '00af1da2fccb49a6085cbd48ba014f3ea927f7d674d3010795680f9a3130bbba'
    target = digest(new)
    assert target == '6a9aecbc464f7ed9cd1818964031d8ab6c4f4cb217ebb2c1a866dd9f4f69ecfd'
    od, nd = directory(old), directory(new)
    assert od.keys() == nd.keys()
    unchanged = {}
    for name in nd.keys() - {'SLPS_028.63', 'MAPMAIN.DAT', 'DUMMY.DAT'}:
        a, b = file_hash(old, od[name]), file_hash(new, nd[name])
        assert a == b, name
        unchanged[name] = b.hex()
    assert read_file(new, nd['SLPS_028.63']) == deployment_text.patch_exe(read_file(old, od['SLPS_028.63']))
    a, b = [repack.dat_entries(read_file(p, d['MAPMAIN.DAT'])) for p, d in ((old, od), (new, nd))]
    assert [i for i, (x, y) in enumerate(zip(a, b)) if x != y] == [2, 19, 23, 24]
    packed_database(a[2], b[2])
    ca, cb = cm.blocks(a[24]), cm.blocks(b[24])
    assert len(ca) == len(cb) and all(x == y for i, (x, y) in enumerate(zip(ca, cb)) if i != 1)
    packed_database(ca[1], cb[1])
    expected = {'MAPMAIN.DAT': read_file(old, od['MAPMAIN.DAT'])}
    title_footer.patch_files(expected, '0.9.12')
    parts = repack.dat_entries(expected['MAPMAIN.DAT'])
    parts[2], parts[24] = b[2], b[24]
    assert repack.dat_pack(parts) == read_file(new, nd['MAPMAIN.DAT'])
    assert title_footer.verify_disc(new, '0.9.12')
    retained = previous['retained_reports']
    for suffix, sha in retained.items():
        assert digest(OUT / ('STT2001_EN_v0.9.7_' + suffix + '.json')) == sha
    issues = dict(previous['issue_reports'])
    for name, item in issues.items():
        assert digest(OUT / item['file']) == item['sha256']
    file = 'STT2001_EN_v0.9.12_issue10_verification.json'
    proof = json.loads((OUT / file).read_text(encoding='utf-8'))
    assert proof['all_checks_passed'] and len(proof['live_page_and_retained_redraw_cases']) == 52
    issues['ISSUE10-VERIFICATION.json'] = dict(file=file, sha256=digest(OUT / file))
    result = dict(version='0.9.12', baseline='0.9.7', previous_public='0.9.11',
                  all_checks_passed=True, all_native_changes_checked=True,
                  baseline_sha256=previous['baseline_sha256'], previous_public_sha256=digest(old),
                  target_sha256=target, prior_audit_sha256=digest(OUT / 'release-v0.9.11/MAINTENANCE-VERIFICATION.json'),
                  retained_reports=retained, issue_reports=issues,
                  retained_report_execution_version='0.9.7', unchanged_file_sha256=unchanged,
                  retention_scope='Historical v0.9.7 font/style/artwork audits retain their execution versions. The v0.9.11 maintenance chain and exact v0.9.12 delta verify stable-token deployment names/labels in both database copies, one level heading, two counter coordinates and title stamps. Font/artwork pixels and dictionary are unchanged; earlier fixes are retained. Executable identity is not claimed: only the exact deployment patch is permitted.',
                  native_changes='Deployment database token packing, exact level-label/counter callers, automatic title stamps and archive relocation/padding.',
                  font_artwork_gameplay_and_save_format_unchanged=True, emulator_verified=False)
    (OUT / 'STT2001_EN_v0.9.12_maintenance_verification.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('PASS: complete deployment/counter/database/title delta and retained audit chain.')


if __name__ == '__main__':
    main()
