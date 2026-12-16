"""Exp 15, arm g4spec_nocheck: the geometry capture of capture_site plus the Exp 11 switch that turns g4spec's checks
off (exp11_nocheck/nocheck_site/sitecustomize.py), both run unchanged from their own files."""
import pathlib as _pl
_here = _pl.Path(__file__).resolve().parent
for _f in (_here.parent / "capture_site" / "sitecustomize.py", _here.parent.parent / "exp11_nocheck" / "nocheck_site" / "sitecustomize.py"):
    exec(compile(_f.read_text(encoding="utf-8"), str(_f), "exec"))
