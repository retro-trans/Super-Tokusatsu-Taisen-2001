# Issue #10: deployment text object exhaustion

Report: https://github.com/retro-trans/Super-Tokusatsu-Taisen-2001/issues/10.
Investigated on 2026-12-04 using the attached v0.9.1 DuckStation save state
and the public v0.9.11 executable/database. Release requested on 2026-12-04 for the exact tested v0.9.12 image.
No issue reply or closure is included in this publication.

## Cause

The native text allocator has 255 retained objects. Long English unit and
pilot names occupy both deployment columns. The supplied state already
owns 253 objects before opening the `Select units to sortie.` popup.
Executing its original popup routine allocates only `S` and `el` before
the pool fills, reproducing `Sel`.

On exhaustion, the allocator at `0x8004be94` returns the first text object's
address instead of a new object. Subsequent popup glyphs overwrite that
existing object. In the supplied RAM, this turns the `M` in the group-18
name into the popup's final dot at (172,120), while its owner stays group
18. This explains both the stray punctuation and disappearing/corrupted
name glyphs; which existing text is damaged depends on allocation order.
The name strings themselves remain intact.

## Fix

`tools/deployment_text.py` re-encodes English runs in unit names (database
indices 0x000–0x0ff), pilot names (0x200–0x2ff), and three deployment labels
(0xb62, 0xb63, 0xb66) using the existing stable extended font tokens.
Only runs of known English tokens are packed. All spelling, spaces,
controls, placeholders and terminators are preserved. Each retained token
expands into the same individual GPU glyphs and advances. The dictionary,
font atlas, persisted name IDs and save format remain unchanged.

The deployment renderer draws one yellow `Lv.` column heading at (260,48)
instead of repeating it ten times. Its original right-aligned numeric
levels remain at their original positions. This frees another 18 objects
on a full page. The patch replaces the 40-byte level-label caller at
0x80043ae4 and moves the remaining-unit count from x=264 to x=284 in its
initial and live-update callers (0x80043bbc/0x80043ce8). This gives the
English `Left:  ` label a four-pixel gap before a two-digit count and keeps
the value inside x=300. It allocates no new runtime storage and does not
alter the native 255-object limit or heap boundary.

Both MAPMAIN database copies are rebuilt: entry 2 and entry 24/block 1.
The change is enabled for builds v0.9.12 onward; historical build recipes
remain unchanged. Both title copies automatically show the exact build
version and `github.com/retro-trans`.

## Verification

Run the issue-specific native fixture with the 2 MiB RAM extracted from
the report's state (keep the state/RAM local under ignored `work/source/`):

```powershell
C:/Python/python.exe tools/check_deployment_pool.py --version 0.9.12 --ram work/source/issue10/ram.bin
C:/Python/python.exe tools/check_public_build.py 0.9.12 --verify
```

The fixture executes the real deployment state handler, database resolver,
raw/numeric text routines, allocator/finalizer and English font sorter.
It reproduces the old truncation and name-object overwrite, checks all
four reported roster pages, rotates/reverses all 34 actors through the
row positions, and runs 20 repeated redraw/finalize cycles. A separate
stress fixture uses the ten longest matching default human names from
the complete friendly-name database. Unit and pilot columns remain
distinct, including alternate forms and persisted protagonist names.
Both initial and live remaining-count rendering are checked, including
0/1/9/10/99 and the transition from one digit to two.
An additional 52 cases use actual page inputs and retained roster redraws
without resetting the object pool. The corrected first reported page uses
207/255 objects; all 38 fresh/reordered roster cases use at most 221. The
long-name stress case uses 253, or 254 with a two-digit remaining count.

All changed database rows decode identically and retain their widths and
controls. Native GPU packet comparisons check representative changed
names and all three deployment labels (25 identical renders). The generated preview is a native
glyph reconstruction on a schematic background, not an emulator capture.
Map rendering is omitted; controller, window geometry and generic engine
registration are modeled. Full emulator playback remains unverified.

The English-only rebuild has zero problems. Preservation checks allow only
the exact deployment caller, packed database copies and version stamps;
all ten other game files, the original movie banks, native font sheets,
gameplay tables and earlier #8/#9 fixes are unchanged. All 112,821 rebuilt
or relocated Form 1 sectors pass EDC/ECC. Both completed title copies
verify, and the completed title image was visually inspected.

For testing an updated disc, boot it normally and load an in-game memory
card save. A DuckStation save state includes the old executable and text
objects in RAM; changing the disc does not update that stored code. The
historical state is used as a regression fixture, not converted for users.

Local artifacts and verification reports use the `STT2001_EN_v0.9.12_`
prefix in `work/output/`. The optional v0.9.11 font compatibility package
remains compatible because no font image or glyph ID changes.

The 125,779-byte local upgrade
`STT2001-English-v0.9.11-to-v0.9.12.xdelta` decodes through the Retro Trans
Tools engine to the exact 725,316,816-byte image. Target SHA-256:
`6a9aecbc464f7ed9cd1818964031d8ab6c4f4cb217ebb2c1a866dd9f4f69ecfd`.
The source is the public v0.9.11 image (SHA-256
`00af1da2fccb49a6085cbd48ba014f3ea927f7d674d3010795680f9a3130bbba`).
