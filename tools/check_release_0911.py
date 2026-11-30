"""Bind historical font/art audits to the complete v0.9.11 maintenance delta."""
import json
import subprocess
import sys

from check_maintenance_release import ROOT, OUT, digest
from check_graphics_build import directory, read_file, file_hash
import battle_text_cache
import insert
import repack


def main():
    for tool, version in [('check_issue8.py', '0.9.10'), ('check_issue9.py', '0.9.11')]:
        subprocess.run([sys.executable, str(ROOT/'tools'/tool), '--version', version],
                       cwd=ROOT, check=True)
    original_audit=json.loads((OUT/'release-v0.9.9/MAINTENANCE-VERIFICATION.json').read_text(encoding='utf-8'))
    assert original_audit['all_checks_passed']
    baseline=OUT/'STT2001_EN_v0.9.7.bin'
    previous=OUT/'STT2001_EN_v0.9.9.bin'
    target=OUT/'STT2001_EN_v0.9.11.bin'
    assert digest(baseline)==original_audit['baseline_sha256']
    assert digest(previous)==original_audit['target_sha256']=='894c64cc62527e7c8362cd1db276e3521c21d235046257deb4fc7b548b7881aa'
    target_hash=digest(target)
    assert target_hash=='00af1da2fccb49a6085cbd48ba014f3ea927f7d674d3010795680f9a3130bbba'
    od,nd=directory(previous),directory(target)
    unchanged={}
    for name in nd.keys()-{'BATTLE.DAT','MAPMAIN.DAT','DUMMY.DAT'}:
        a,b=file_hash(previous,od[name]),file_hash(target,nd[name])
        assert a==b,name
        unchanged[name]=b.hex()
    old=repack.dat_entries(read_file(previous,od['BATTLE.DAT']))
    packed=[battle_text_cache.pack_entry(e,insert.EF)[0] for e in old]
    assert repack.dat_pack(packed)==read_file(target,nd['BATTLE.DAT'])
    reports=original_audit['retained_reports']
    for suffix,sha in reports.items():
        assert digest(OUT/('STT2001_EN_v0.9.7_'+suffix+'.json'))==sha
    issues={}
    for number,version in [(8,'0.9.10'),(9,'0.9.11')]:
        file='STT2001_EN_v%s_issue%d_verification.json'%(version,number)
        issues['ISSUE%d-VERIFICATION.json'%number]=dict(file=file,sha256=digest(OUT/file))
    result=dict(version='0.9.11',baseline='0.9.7',previous_public='0.9.9',
                all_checks_passed=True,all_native_changes_checked=True,
                baseline_sha256=original_audit['baseline_sha256'],
                previous_public_sha256=original_audit['target_sha256'],target_sha256=target_hash,
                prior_audit_sha256=digest(OUT/'release-v0.9.9/MAINTENANCE-VERIFICATION.json'),
                retained_reports=reports,issue_reports=issues,
                retained_report_execution_version='0.9.7',
                unchanged_file_sha256=unchanged,
                retention_scope='Original v0.9.7 font/style/artwork audits retained under exact native-asset comparisons. v0.9.9 corrections are retained; the new complete delta checks verify lossless packing of 20 caption blocks, four Lab separators and automatic version stamps. The original audit versions remain recorded.',
                native_changes='Lossless BATTLE caption packing; four MAPMAIN suffix spaces, their compressed copy and exact automatic title stamps; normal archive relocation/padding.',
                font_artwork_executable_gameplay_and_saves_unchanged=True,emulator_verified=False)
    (OUT/'STT2001_EN_v0.9.11_maintenance_verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('PASS: public source/target hashes, complete caption/Lab deltas and retained native-asset audit hashes.')


if __name__=='__main__':main()
