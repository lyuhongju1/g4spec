# Study materials

Code, inputs and summary results of the g4spec study. Folder names match the working layout, so the paths in the
pre-registration hash files resolve from this folder. To cite these materials, see `CITATION.cff` at the
repository root.

| Folder | Topic | Contents |
|---|---|---|
| `exp1_overlap/` | Overlap-check accuracy | mutation and curved-contact sets, Geant4 overlap-check comparison, and a later run of Geant4's check at 10^5 and 10^6 points with timings (`PLAN_res1e6.md`, `analyze_res.py`) |
| `exp2_equivalence/` | Agreement with a hand-written program | hand-written geant4-pybind calorimeter and the g4spec comparison |
| `exp3_physics/` | Reference values | reference-value checks (muon energy loss, Moliere radius) |
| `exp4_silent/` | Silent geometry errors | the four geometry mistakes simulated without validation |
| `exp5_agents/` | Agents with and without g4spec | agent harnesses, task definitions, references, graders, analyses, pre-registrations and their hash files, runner logs and graded results of every agent experiment |
| `exp9_external/` | Tasks with external answer keys | task generator, candidate grids, NIST tables as downloaded, calibration, Geant4 example sources and reference simulations |
| `exp10_guide/` | Raw bindings with a usage guide | the geant4-pybind guide, harness, runner, pre-registration and hash file, grading and analysis outputs, results |
| `exp11_nocheck/` | g4spec with its checks switched off | the `sitecustomize.py` that disables the checks, harness, runner, re-validation of executed specifications, pre-registration and hash file, grading and analysis outputs, results |
| `exp12_template/` | Raw bindings with a corrected-template guide | the corrected guide, harness, runner, pre-registration and hash file, grading and analysis outputs, results |
| `exp13_realcheck/` | Published detector geometries | the GDML importer that feeds Geant4's volume tree to the g4spec checks, the Geant4 overlap-check and adjudication scripts, the source list with commits and hashes, a fetch script, release-history scan, all check outputs and results, and the count of agent runs that switched on Geant4's check |
| `exp14_shallow/` | Shallow overlaps | overlaps of 1, 10 and 100 um simulated against corrected detectors with a null repeat, and Part C on the published LArIAT and MOLLER geometries with the scripts that correct them, pre-registration and hash file, run outputs, analyses and results, plus an exploratory higher-statistics rerun of the sampling calorimeter (`followup_hi/`, plan written before the runs) and an exploratory control with valid geometries of the same layout (`followup_ctrl/`, plan written before the runs) |
| `exp15_hard/` | Tasks with nested and crowded geometry | the 12 harder tasks and their keys, harness, runner, the geometry capture (`capture_site/`, `nocheck_capture_site/`), the Geant4 overlap referee, pre-registration with three amendments and hash file, grading, geometry-check and analysis outputs, a known-bad test of the corrected geometry check (`known_bad_test/`), results |
| `linux_replication/` | Linux replication | the non-agent experiments repeated on a Linux node |
| `figures/` | Figures | plotting scripts and the figures |
| `human_check/` | Blind grading check | hand-graded sample of 24 runs and its agreement with the script |

Simulation output in Parquet format is not included; every script regenerates it. The full agent transcripts
(`result.json` and `transcript.json` for each run, 3168 files) are in the archive
`transcripts/g4spec_agent_transcripts.tar.gz` (33 MB). In 8 runs an agent printed its environment or listed folders outside
its run directory. Lines naming unrelated host folders, files and tools were replaced by a marker such as
`[redacted: 10 lines of unrelated host directory listing]` or `[redacted host path]`, in both `result.json` and
`transcript.json`. Answers, verdicts, turns, commands, exit codes and costs are unchanged. The runs are
`main_e/claude-haiku-5-5__raw__f4_cu_0p08mev__r0`, `main_e/claude-sonnet-5-5__g4spec__f6_field_mu__r0`,
`main_e/claude-sonnet-5-5__raw__f3_al_proton_15mev__r2`, `main_oa/partB/qwen_qwen3.6-27b__raw__stack_overlap__r0`,
`main_oa_e/qwen_qwen3.6-27b__g4spec__f6_b1_bone__r0`, `main_oa_e/qwen_qwen3.6-27b__g4spec__f6_field_p__r0`,
`main_oa_e/qwen_qwen3.6-27b__raw__f3_au_proton_30mev__r2` and `main_oa_e/qwen_qwen3.6-27b__raw__f6_b1_bone__r0`.
Extract it from inside `study/` (`tar -xzf transcripts/g4spec_agent_transcripts.tar.gz`)
to restore the run folders under `exp5_agents/`; `figures/make_figs_exp9.py` reads them.
Interrupted open-weight runs that never wrote a transcript are not in the archive. These are two of the five runs of
the rate-limit false start (`raw__nai_walls__r1`, `raw__pb_no_interaction__r1`), the two runs stopped by the reboot and
the two hung runs. Their folders held at most a partial simulation script written by the agent, and each was repeated.

The guide and no-check experiments have their own archive, `transcripts/g4spec_agent_transcripts_exp10_11.tar.gz`
(8 MB), with `result.json`, `transcript.json` and every executed `spec.input.txt` for each of their 420 runs, plus the
runner logs. Extracting it from inside `study/` restores `exp10_guide/main_g/` and `exp11_nocheck/main_n/`, which
`revalidate_n.py` reads. In 3 runs (`qwen_qwen3.6-27b__raw_guide__f6_b1_bone__r0`, `r1` and `r2`) lines naming
unrelated host folders were replaced by the same markers; nothing else changed. One no-check run crashed the harness
before writing any record and was repeated once; its console output is in `exp11_nocheck/failed_attempts/`.

## Pre-registrations

Each agent experiment has a protocol (`exp5_agents/PREREGISTRATION*.md`) and a hash file (`*.sha256`) recorded
before its main runs. Paths in the hash files are relative to `exp5_agents/` for the first experiments and to
`study/` for the external-key experiment. A hash file can hold several dated blocks, one per freeze, amendment or
deviation. A file changed under a recorded amendment or deviation matches a later block (for the external-key
experiment, `PREREGISTRATION_E.deviation3.sha256`). The harnesses were revised between experiments, and earlier frozen versions are kept under their own names.

| Experiment | Hash file | Harness as frozen |
|---|---|---|
| Well-specified tasks | `PREREGISTRATION.sha256` | `agent_run_exp5.py` |
| Realistic and impossible tasks | `PREREGISTRATION_H.sha256` | not preserved (see below) |
| Impossible tasks without the buildability rule | `PREREGISTRATION_X.sha256` | `agent_run.py` |
| First open-weight experiment | `PREREGISTRATION_OA.sha256` | `agent_run_oa_exp8.py` (latest block) |
| External answer keys | `PREREGISTRATION_E*.sha256` | `agent_run_e.py`, `agent_run_oa_e.py` (`deviation1`) |
| Raw bindings with a guide | `exp10_guide/PREREGISTRATION_G.sha256` | `exp10_guide/agent_run_oa_g.py` |
| g4spec without checks | `exp11_nocheck/PREREGISTRATION_N.sha256` | `exp11_nocheck/agent_run_oa_n.py` |
| Shallow overlaps | `exp14_shallow/PREREGISTRATION_S.sha256` | `exp14_shallow/run_shallow.py` |
| Tasks with nested and crowded geometry | `exp15_hard/PREREGISTRATION_H.sha256` (freeze and amendment 2) | `exp15_hard/agent_run_oa_h.py` |

A copy verifies by content (`sha256sum` of the copy equals the recorded hash). The `agent_run.py` frozen for the
realistic-task experiment was not preserved; the current file is the version frozen for the follow-up experiment,
which runs it with a `--taskset` option. The current `agent_run_oa.py` includes the change made after two open-weight
runs hung, so that the command time limit ends the whole process tree, and therefore matches no recorded hash.
The external-key hash files name two package files by their working paths (`../g4spec-work/g4spec/...`). In this
repository they are `src/g4spec/analysis.py` and `skills/g4spec/SKILL.md`, and both match. The hash files of the
guide and no-check experiments use paths relative to `study/`; the no-check file also names `SKILL.md`,
`validate.py` and `runner.py` by their working paths, which match `skills/g4spec/SKILL.md`, `src/g4spec/validate.py`
and `src/g4spec/runner.py` here.

## Blind grading check

`human_check/` holds the stratified sample of 24 runs that the author graded by hand without seeing the automatic
verdicts (`SAMPLE.md`), the hand verdicts (`verdicts.csv`), the automatic verdicts (`automatic_verdicts.json`)
and the agreement (`RESULT.md`).

## Environments

The agent runs used Geant4 11.4.1 through geant4-pybind 0.1.3 on Windows 11, with g4spec 0.1.0 (0.1.1 for the
external-key, guide and no-check experiments). The build used before 0.1.1 still reported its version as 0.1.0, as
the transcripts print, but already held the local search of the overlap and containment checks; it is not kept
separately in this repository.

The field `ran_checkoverlaps` in `exp5_agents/main_x/graded_auto.json` (contradictory tasks) comes from a pattern
match on the strings `CheckOverlaps` and `checkOverlaps` and misses the check requested by passing True as the last
argument of G4PVPlacement. It reads False for
all four raw Opus runs on the crossed rods, although each of them ran the check and reported that it passed. The counts
in the manuscript come from `exp13_realcheck/count_overlap_checks.py` (`overlap_check_counts.txt`) and from reading
the transcripts. The registered file is left unchanged. Claude models were called through the Anthropic API; the open-weight models through
OpenRouter. API keys are read from the environment and are not part of this repository.

## Exp 12 and Exp 13 data

The Exp 12 runs are in `transcripts/g4spec_agent_transcripts_exp12.tar.gz` (3 MB); extracting it from inside `study/`
restores `exp12_template/main_t/` and the two folders of runs cut off by the host's low-memory guard. The paths in
`exp12_template/PREREGISTRATION_T.sha256` resolve from `study/`.

The published GDML files of Exp 13 are not redistributed. `exp13_realcheck/fetch_sources.py` downloads each from GitHub
at the recorded commit and checks its SHA-256 against `data/sources.json` and `data2/sources.json`. Two earlier passes
of the scan, before the duplicate-name fix and before Geant4's report limit was raised, are not included; their
findings are superseded by `out/` and `adjudicate/`.

## Exp 14 and Exp 15 data

The paths in `exp14_shallow/PREREGISTRATION_S.sha256` and `exp15_hard/PREREGISTRATION_H.sha256` resolve from `study/`.
Exp 14 Part C reads the LArIAT and MOLLER files fetched by `exp13_realcheck/fetch_sources.py`; the corrected GDML is
not stored and is rebuilt by `exp14_shallow/partC/make_lariat_corrected.py` and `make_moller_corrected.py`, whose edit
logs are in `partC/verify/`. The departures of Part C from the registered corrections are described in
`partC/RESULTS_C.md`.

The Exp 15 runs are in `transcripts/g4spec_agent_transcripts_exp15.tar.gz` (10 MB); extracting it from inside `study/`
restores `exp15_hard/main_h/`, the four runs cut off by the host's low-memory guard (`main_h_cutoff1/`) and both pilots.
Each run keeps its result, transcript, the agent's scripts and specifications, and the referee's verdict on every
captured geometry. The captured GDML files are not stored. The task set was renamed from `tasks_h.py` to
`tasks_hard.py` by Amendment 1.

The first pass of the Exp 15 geometry check could not open any captured file, and its "no silent error" result was
an artifact. Amendment 3 of `exp15_hard/PREREGISTRATION_H.md` describes the three faults; `check_geom_h_v2.py` is
the corrected checker, `main_h/geomcheck.json` its result, and the first pass is kept as `*_badpath1*`.
`revalidated_n.json` holds the re-validation, with g4spec's checks, of every specification the agents ran
(`revalidate_n.py`, from Exp 11). The transcript archive now also holds the corrected `capture_check/` folders.
