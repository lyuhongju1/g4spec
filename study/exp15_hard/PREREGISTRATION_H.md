# Exp 15: harder agent tasks (pre-registration)

Written 2026-12-15 before any Exp 15 agent run; frozen with its code by PREREGISTRATION_H.sha256. Approved by the
author on 2026-12-15 with a hard cap of $60 for pilot and main runs together, open-weight models only.

## Question
On detectors where a silent geometry error is easy to make (nesting, curved contact, layers that exactly fill their
envelopes, rotation, cones), do agents build geometries with overlaps or volumes outside their mothers, and do g4spec's
pre-run checks change that and the correctness of the answers?

## Tasks
12 tasks in tasks_h.py, built by build_tasks_h.py, each describing a buildable geometry (h1 NaI in reflector in can
inside a lead ring; h2 HPGe well detector in a vacuum cryostat; h3 nested spheres; h4 wrapped 3 x 3 crystal matrix;
h5 sampling modules whose layers fill each module exactly; h6 beam pipe and silicon barrel with supports; h7 sensors
rotated 20 degrees inside thin envelopes; h8 drift chamber with four gas layers; h9 staggered hodoscope; h10 tiles in
a steel frame; h11 tungsten collimator with a conical bore; h12 water pipe in aluminium in lead). The key of each is
the observable of a long g4spec simulation of the geometry as described (keys_h.json); the tolerance is the larger of
3% and four times the relative statistical error at the minimum number of events the prompt asks for. COMMON_RULES
are those of Exp 9. Before the freeze, after a first pass of the keys and before any agent run, six tasks were
tightened so that every tolerance is 3 to 6%: the minimum events were raised for h2, h3, h11 and h12, and h6 and h7
ask for the median instead of the mean, whose Landau tail made it converge slowly. Final keys and tolerances are in
keys_h.json and tasks_h.py. The keys come from g4spec simulations, so the task set does not test g4spec's physics, only whether
the agent builds and simulates the described detector.

## Arms and runs
raw (geant4-pybind, no guide), raw_guide2 (the corrected-template guide of Exp 12), g4spec, g4spec_nocheck (g4spec with
its checks switched off by the Exp 11 switch). Models gpt-oss-120b and Qwen3.6-27B through OpenRouter on DeepInfra,
as in Exp 9 to 12. Main: 12 tasks x 4 arms x 2 models x 3 repeats = 288 runs, in random order within each repeat
layer (seed 20261216), 2 workers at idle priority, 50 turns, $1.00 per run.
Pilot first: tasks h2, h5, h7, h11 x 4 arms x 2 models x 1 run = 32 runs (folder main_pilot, repeat index 9). The
pilot is not part of the analysis. The main runs follow without a further decision unless the pilot shows a fault
of the harness, the capture or a task (a key that cannot be reached, a prompt that is ambiguous, a capture that fails
in an arm); such a fault is fixed, recorded as an amendment with a new hash block, and the pilot is repeated.
Spend: the runner stops claiming runs when the total of all Exp 15 runs reaches $57, so pilot and main together stay
below $60. Runs not started because of the stop are reported as missing.

## Geometry capture and check
In every arm a sitecustomize on PYTHONPATH (capture_site/, nocheck_capture_site/) writes the world volume as GDML after
each BeamOn the agent's code calls, to <run>/capture outside the agent's folder, with its output silenced. After the
runs, check_geom_h.py runs Geant4's CheckOverlaps on every placement of every captured geometry at 10^6 points
(tolerance 0) and g4spec's checks through the Exp 13 route. A geometry has a confirmed silent error when Geant4
reports an overlap or protrusion of at least 1 um or a volume fully inside another.

## Outcomes
Primary: (1) silent error in the last geometry the run simulated, rate per arm; (2) correct answer (grade_h.py, the
Exp 9 rule). Contrasts for both: g4spec vs g4spec_nocheck (do the checks matter here) and g4spec vs raw_guide2
(interface with checks vs documentation). Pooled over models: Fisher exact test, Holm over the four tests, plus the
paired per-task comparison (tasks ahead, behind, tied; Wilcoxon) as in Exp 10 to 12.
Secondary: silent error in any simulated geometry; raw vs raw_guide2; correct answers among runs with and without a
silent error; runs with no captured geometry; how many confirmed errors g4spec also flags; per model and per task
tables; turns and cost.

## Reading (fixed now)
- If g4spec has fewer silent errors than g4spec_nocheck at Holm p < 0.05, the checks prevent silent errors on these
  tasks. If correctness also differs at Holm p < 0.05, they change the answers; if not, the errors they prevent did
  not change the answers at these tolerances, and the paper says so.
- If silent errors are no rarer with g4spec than without its checks, the paper states that on these tasks the checks
  did not change outcomes, with the rates.
- The g4spec vs raw_guide2 contrasts are read the same way for the interface together with its checks.
- If fewer than 5 silent errors occur in g4spec_nocheck and raw_guide2 together, the tasks did not draw such errors
  out and the comparison is reported as uninformative.
Analysis: analyze_h.py.

## Limits fixed now
Two models, 12 tasks written by the author, keys from g4spec. The capture sees only geometries an agent simulated with
BeamOn through geant4_pybind. CPU shared with other jobs on the laptop at idle priority.

## Amendment 1 (2026-12-15 13:14 local, after the first pilot launch, before any agent request)
The first pilot launch failed in all 32 runs before the first model request (no cost): the harness imported
exp5_agents/tasks_h.py, the Exp 6 task set, whose name the new task set shared. The new task set is renamed
tasks_hard.py (contents unchanged; references to tasks_h.py above mean this file), the harness puts its own folder
first on the import path, and the 32 empty run folders are kept in main_pilot_aborted1_nameclash/. The pilot is run
again unchanged otherwise.

## Amendment 2 (2026-12-15 14:29 local, after the second pilot, before any main run)
The second pilot (32 runs, $2.87, kept in main_pilot_run1_amend2/ with its grades in
main_pilot_run1_amend2_graded_h.json, counted in the spend) showed three faults of the kinds named above.
1. Task h11, an ambiguous prompt. "A Gaussian angular spread of sigma 0.05 rad" admits two readings. The key uses
   g4spec's, a Gaussian angle in each of two projections, while all three raw-arm answers (3 of 3) used a Gaussian
   polar angle and came out 13 to 14% above the key. The prompt now states the convention (angles a and b in the xz
   and yz planes drawn independently with sigma 0.05 rad, direction proportional to (tan a, tan b, 1)). The geometry,
   the key and the tolerance are unchanged, and no other task has an angular spread.
2. Harness, a provider error read as the agent's reply. In one run the provider returned a reply with finish reason
   "error" and no content, which ended the run as if the agent had stopped without an answer. Such a reply is now
   retried twice and then ends the run as an infrastructure failure (stop api_error_finish). As in Exp 12, a run
   that ends on an infrastructure failure (api_error_*, empty_response) is repeated once; the runner moves the first
   attempt to <out_dir>_infra1/, which the spend still counts, and runs the slot again.
3. Capture, visible in tracebacks. When an exception passed through the wrapped BeamOn, the agent's traceback showed
   a frame of capture_site/sitecustomize.py (7 of 32 transcripts), and one agent then read that file. The capture now
   keeps its own frames out of every traceback (uncaught exceptions and the traceback module) and copies the name and
   documentation of the wrapped methods. A test with an exception raised inside BeamOn gives the same traceback with
   and without the capture, and the capture still records the geometry (BeamOn and /run/beamOn, both arms' loaders).
The pilot is repeated unchanged otherwise, in main_pilot/.

## Amendment 3 (2026-12-16 17:06 local, after the main runs and their first analysis)
The first pass of the registered geometry check over main_h/ (check_geom_h.py, 2026-12-16 10:52) produced no valid
check. Three bugs of the checker, not of the runs, were found while answering a review question about why the
g4spec_nocheck arm showed no error although the checks had blocked specifications in 12 g4spec runs.
1. Path. check_geom_h.py runs Geant4 with its working directory in the capture folder but passed the GDML path as
   given. Invoked with the relative argument main_h (the pilot pass had used an absolute path), Geant4 could open no
   file, every capture ended with g4_ok false, and the analysis counted runs with no valid check as runs without an
   error. The first report of "0 silent errors in 288 runs" (RESULTS_H.md before this amendment) was this artifact.
2. Units. Geant4's G4BestUnit printed some depths in inches, because g4_on_gdml.py defines the inch for MOLLER. The
   parser knew only metric units and read those depths as 0, below the 1 um threshold.
3. Cache names. Cache files were named by the capture's stem cut at its first dot, so captures written in the same
   second shared one cache file, and the g4spec comparison read a file name that was never written.
check_geom_h_v2.py fixes the three and checks byte-identical captures of one run once. The decision rule, threshold
(1 um, Geant4 at 10^6 points), records and analysis (analyze_h.py, unchanged) are as registered. The first pass is
kept in main_h/geomcheck_badpath1.json, main_h/*/capture_check_badpath1/, geomcheck_main_stdout.txt and
analyze_main_stdout_badpath1.txt. The corrected pass: main_h/geomcheck.json, geomcheck_v2_stdout.txt,
analyze_main_stdout.txt. All 288 runs were checked again, 224 with a captured geometry, with no failed check.
