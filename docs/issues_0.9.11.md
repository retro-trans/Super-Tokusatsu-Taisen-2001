# Issue #9: Lab confirmation spacing

Report: https://github.com/retro-trans/Super-Tokusatsu-Taisen-2001/issues/9.
Fixed locally on 2026-11-29. The screenshot after Scenario 19 shows
`Dr. Saharaassigned.` in the scientist confirmation popup.

The native composer at 0x80065eac draws the scientist's name with the large
text drawer, then appends a separately translated suffix at the returned
right edge. The English suffix had no leading space. This is a missing
separator in assembled text, with no change needed in the renderer.

Add exactly one leading space to four related Lab suffixes:

| Database index | Translation UID | Suffix |
|---|---|---|
| 0xc42 | U21050 | ` assigned.` |
| 0xc43 | U21051 | ` withdrawn.` |
| 0xc44 | U21052 | ` to develop.` |
| 0xc45 | U21053 | ` to produce.` |

The main database at MAPMAIN entry 2 and compressed copy at entry 24,
block 1, are rebuilt from these overrides. Only these four database rows
change. Both automatic title copies are stamped with v0.9.11 and
github.com/retro-trans. Every other MAPMAIN entry and compressed block is
preserved apart from the exact title stamps.

`tools/check_issue9.py --version 0.9.11` executes the real confirmation
composer, object allocator, glyph lookup and native font sorter. It
reproduces the old joined wording and verifies the corrected three-pixel
space before the suffix's first visible letter. It also checks 234 prompts:
assignment/withdrawal for all 21 scientists, and both development/production
paths for all 48 catalog names. Every prompt stays on one line, with a
maximum right edge of x=207 against the x=256 content limit. Saved state,
scientist names, costs and confirmation behavior are preserved.

The completed local v0.9.11 image has zero build problems. The stripped
English-only source rebuild matches. All 468 MAPMAIN sectors pass EDC/ECC,
and all raw disc bytes outside that archive match v0.9.10. This preserves
the entire issue #8 battle-caption repair, executable, native font,
portraits, movies/audio, gameplay and saves. Both title copies verify and
the completed title preview was inspected. The v0.9.9 optional font package
remains compatible.

Native glyph reconstruction: `work/ui/issues/issue9-native-v0.9.11.png`.
The report screenshot is `work/ui/issues/issue9-main.png`. The reconstruction
shows actual native glyph packets on a schematic popup; emulator playback
remains unverified.

Local image: `work/output/STT2001_EN_v0.9.11.bin`, with a matching CUE.
Both local upgrades decode through the Retro Trans Tools engine to the
exact 725,316,816-byte target, SHA-256
`00af1da2fccb49a6085cbd48ba014f3ea927f7d674d3010795680f9a3130bbba`:

- Public v0.9.9 to v0.9.11: 142,333-byte bare xdelta.
- Local v0.9.10 to v0.9.11: 13,097-byte bare xdelta.

Verification files use the `STT2001_EN_v0.9.11_` output prefix. No GitHub
release, issue #9 comment or closure was made.
