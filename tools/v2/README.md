# Anbu 2.0.0 measurement tools (harness only, never shipped)

Every number in `docs/v2/ENGINEERING_REPORT.md` comes from these scripts. They drive the real processor through
`AnbuRender` (build with `-DANBU_BUILD_TOOLS=ON`) and compare it with a build of 1.0.0 (e57fd34).

```bash
export ANBU_RENDER_V1=<path to a 1.0.0 AnbuRender>  ANBU_RENDER_V2=build/AnbuRender_artefacts/Release/AnbuRender
python3 tools/v2/color_measure.py      # §4 H2/H3/THD, v1 vs Color variants A/B/C
python3 tools/v2/alias_measure.py      # §7 folded harmonics, FIR vs IIR
python3 tools/v2/mix50.py              # §7 Mix 50 comb (phase), FIR vs IIR
python3 tools/v2/limit_measure.py      # §6 static ratio above the knee, burst peaks
python3 tools/v2/autogain_eval.py      # §5 Auto Gain vs an independent BS.1770 meter (pyloudnorm), synthetic corpus
python3 tools/v2/ag_jump.py            # §5.3 PR jumps: peak excess, settled tone
python3 tools/v2/sub_program.py        # §3 bass/vocal balance and pumping on programme material
python3 tools/v2/color_curve_table.py  # §4.2 isolated curve table (Data Pack reproduction)
```
Requirements: python3 with numpy, scipy, pyloudnorm.

`lab/` holds the §3 sub-bass isolation harness: `sub_lab.cpp` runs the 1.0.0 core (`AnbuCore_v1_lab.h`, a copy with
harness switches for frozen G, zeroed vc, no dG, bounded escape, 20 Hz detector) at base rate.
`g++ -O2 -std=c++17 -Itools/v2/lab tools/v2/lab/sub_lab.cpp -o sub_lab && tools/v2/lab/grid.sh > grid.txt`.
`guard_check.py` compares the streaming Limit guard (`Tests/GuardOracle.cpp`) with the offline oracle of Data Pack §6.2.
The corpus in `corpus.py` is synthetic (no recordings came with the handoff).
