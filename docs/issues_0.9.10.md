# Issue #8: AH-1S / Sawa battle-caption corruption

Report: https://github.com/retro-trans/Super-Tokusatsu-Taisen-2001/issues/8.
Investigated and fixed locally on 2026-11-29. Screenshot:
`work/ui/issues/issue8-main.png`.

## Cause

The native loader at 0x8004f870 clamps a battle-caption copy to 0x2000 bytes.
The two caches start at 0x80120000 and 0x80122000. The next battle-state
area begins at 0x80124000; enlarging the caches in place would overlap it.
Caption data follows the portrait TIM at byte 0x8434 of each relevant
BATTLE entry. Sector padding is not part of the meaningful caption budget.

Twenty English blocks exceeded the 8,192-byte cache. BATTLE0068 needs 10,176
bytes before packing, with Sawa's lines near the end. Their table indices
are valid on disc, but their targets fall beyond the copied data. When
loaded into the first cache, those addresses read the other side's caption
memory. This reproduces garbled captions and apparent overlap with the
opponent's response. It is a caption-buffer problem, rather than a weapon
stat or small-target rule.

## Repair

`tools/battle_text_cache.py` uses the existing native font's extended tokens
to encode speaker names more efficiently and shares identical complete
caption strings. It preserves every table index, speaker spelling, body
word code, control code and terminator. The body typewriter sequence stays
unchanged. Only the twenty oversized blocks are repacked.

The largest packed block occupies 8,016 bytes, within the original cache.
Future oversized blocks are packed during v0.9.10+ builds; a block that
still exceeds capacity stops the build. Historical versions keep their
previous insertion behavior. The English-only rebuild uses the same gate.

No native code, font atlas, encoding dictionary, palette, portrait or
gameplay/save bytes change. The original buffers and native load paths are
retained. The existing v0.9.9 optional font package remains compatible.

## Verification

`tools/check_issue8.py --version 0.9.10` checks the completed disc:

- All 22,176 caption-table references have complete strings within 8 KB.
  These are logical references, including aliases, rather than unique text
  counts. Visible text, body codes, controls and terminators match v0.9.9.
- All twenty blocks run through the actual native capped loader and
  incremental memcpy worker, in both cache orientations: forty cases.
  Loading either block preserves the other cache and the following memory.
- The v0.9.9 Sawa tail reads incorrect data with the same native loader;
  the repaired table resolves every caption correctly after loading.
- Eleven alternative speaker tokenizations produce identical native glyph
  packets, positions and colours, excluding linked-list addresses.
- The executable and all unrelated archive entries are byte-identical.
  STAGE/EVENT, audio, movies and weapon data retain their previous payloads.
  MAPMAIN changes only in the automatic v0.9.10 title stamp.

The completed image has zero build problems. The English-only source
rebuild matches. Earlier response/Stats/terminology regressions pass. All
74 movie payloads are unchanged, the 28 translated streams decode with
original audio, and 62,928 movie/native sectors pass EDC/ECC. Both title
copies verify v0.9.10 and github.com/retro-trans; the completed title image
was also inspected.

The 135,739-byte local upgrade from public v0.9.9 round-trips through the
Retro Trans Tools engine to the exact 725,316,816-byte target:

`494abe71f95e39074eada4829fde221ef8c8563b3cde9fa6db0f48859e5b348d`.

Output: `work/output/STT2001_EN_v0.9.10.bin` and matching CUE;
`work/output/STT2001-English-v0.9.9-to-v0.9.10.xdelta`.
Proofs use the `STT2001_EN_v0.9.10_` output prefix. Emulator battle playback
remains pending. No GitHub release or issue #8 comment/closure was made.
