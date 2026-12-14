"""Exp 11 (PREREGISTRATION_N.md): g4spec 0.1.1 with its pre-run checks switched off.

Loaded through PYTHONPATH in the g4spec_nocheck arm only; the installed g4spec is not modified. A spec that parses
(file, schema, units) returns no issues, so `validate` reports ok and runs are never blocked by a check. Geant4's
native overlap check in the run worker is also switched off. Parse errors are kept, because without a parsed spec no
geometry can be built. Everything else (commands, output, summary, guide) is unchanged.
"""
try:
    import g4spec.validate as _v
    import g4spec.runner as _r
except Exception:  # not the g4spec environment
    pass
else:
    _validate = _v.validate

    def validate(source):
        report = _validate(source)
        if report.spec is not None:
            report.issues = []
        return report

    _start = _r.start

    def start(*args, **kwargs):
        kwargs["native_overlap_check"] = False
        return _start(*args, **kwargs)

    _v.validate = validate
    _r.validate = validate
    _r.start = start
