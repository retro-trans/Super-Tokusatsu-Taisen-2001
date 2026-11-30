# Issue #7: repeated deployment names

Report: https://github.com/retro-trans/Super-Tokusatsu-Taisen-2001/issues/7.
Investigated 2026-11-29 against public v0.9.9 and the original Japanese
SLPS-02863 disc. Screenshot: `work/ui/issues/issue7-main.png`.

The two columns are distinct fields: unit/current-form name on the left,
character/pilot name on the right. All ten people in the report are listed
in their human forms, so both fields contain the same name. This also occurs
in the original Japanese records; the translation did not introduce it.

For example, the two Retsu Ichijouji records are database indices 0x37 and
0x21f; the original Japanese code sequences are identical. Gavan is a
separate unit at 0x38. The corresponding pairs for Goro Watari are 0x50 and
0x22c; Sanagiman, Inazuman and Inazuman Flash have separate unit entries.

`tools/check_deployment_names.py --version 0.9.9` executes the actual native
GUI interpreter with a two-field fixture at x=32/160. It checks all ten
reported human pairs and five alternative form/pilot pairs on both original
and translated executables. Retsu's human fixture displays his name twice;
the Gavan fixture displays Gavan on the left and Retsu Ichijouji on the
right. The Shaider and three Inazuman forms also retain their pilot names.
The interpreter and Select Units descriptor region are byte-identical to
the Japanese executable.

This verifies field behavior and source data. It is not a full deployment
screen emulator capture or a claim that every transformed form can be
selected directly on that screen. The report's lack of column headings is
a clarity issue; replacing the second column with transformed names would
change the original field meaning. No game fix or new build is needed for
the reported duplication. At the user's request, the findings were posted
in [this reply](https://github.com/retro-trans/Super-Tokusatsu-Taisen-2001/issues/7#issuecomment-7244938870)
on 2026-11-29. The issue remains open; no release was made for this inquiry.

Proof: `work/output/STT2001_EN_v0.9.9_issue7_investigation.json`.
