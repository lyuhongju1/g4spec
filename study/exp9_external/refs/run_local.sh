#!/bin/bash
# Exp 9 references, run on the Windows laptop (the Delta copies were cancelled before starting)
cd /c/Users/lyuho/Downloads/g4spec-paper/exp9_external
G=/c/Users/lyuho/Downloads/g4spec-work/g4spec/.venv/Scripts/python.exe; P=/c/Users/lyuho/Downloads/g4spec-paper/.venv-raw/Scripts/python.exe
$G -I ref_examples.py refs 4 > refs/examples.log 2>&1 &
( for s in $(seq 1 26); do $P -I b1_ref.py 40000 $((9600+s)) refs/b1/b1_$s.json > refs/b1/b1_$s.log 2>&1; done ) &
$P -I field_check.py mu 200 9701 > refs/field_mu.log 2>&1
$P -I field_check.py p 200 9702 > refs/field_p.log 2>&1
wait; echo "refs done $(date)" >> refs/examples.log
