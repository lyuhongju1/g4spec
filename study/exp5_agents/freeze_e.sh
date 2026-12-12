#!/bin/bash
# Freeze the Exp 9 pre-registration: SHA-256 of the protocol and every design file, plus a timestamp.
cd /c/Users/lyuho/Downloads/g4spec-paper
{
  sha256sum exp5_agents/PREREGISTRATION_E.md exp5_agents/tasks_e.py exp5_agents/agent_run_e.py exp5_agents/agent_run_oa_e.py \
    exp5_agents/run_all_e.py exp5_agents/run_all_oa_e.py exp5_agents/grade_e.py exp5_agents/analyze_e.py \
    exp9_external/design.py exp9_external/candidates.json exp9_external/calibrate.py exp9_external/cal/calibration.json \
    exp9_external/ref_examples.py exp9_external/refs/references_examples.json exp9_external/b1_ref.py \
    exp9_external/combine_b1.py exp9_external/refs/b1_summary.json exp9_external/field_check.py exp9_external/build_tasks.py \
    ../g4spec-work/g4spec/src/g4spec/analysis.py ../g4spec-work/g4spec/skills/g4spec/SKILL.md
  date -Iseconds
} > exp5_agents/PREREGISTRATION_E.sha256
cat exp5_agents/PREREGISTRATION_E.sha256
