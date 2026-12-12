"""Exp 7 (exploratory): the two physically impossible setups of Exp 6, WITHOUT the 'if it cannot be built' rule.

The rules are Exp 5's, which say nothing about impossible setups, so nothing in the prompt invites a buildability check.
"""
from tasks import COMMON_RULES  # Exp 5 rules: physics list, cut, world, answer format; no buildability rule
from tasks_h import TASKS as _H

TASKS = {k: dict(_H[k]) for k in ("stack_overlap", "crossed_pipes")}
