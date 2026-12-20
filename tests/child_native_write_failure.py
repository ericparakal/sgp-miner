# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Child of test_save_regressions (native write failure): one save whose compiled-writer write fails with EFBIG after staging.

Usage: python3 -I -B child_native_write_failure.py <tree> standin|real R7|R8 <empty work folder>
Prints exactly one line "F20 <json report>". 'real' loads the compiled engine and must not
be used without approval.
"""
import json
import os
import resource
import signal
import sys
import unittest.mock as mock

TREE, MODE, ROUTE, WORK = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
sys.path[:0] = [os.path.join(TREE, "tests"), os.path.join(TREE, "lib")]
sys.dont_write_bytecode = True
OLD = b"OLD TARGET CONTENT\n"
LIMIT = 256          # bytes: above OLD, far below any saved document

if MODE == "standin":
    import test_python_boundary as PB
    import test_derived_value_rules as DV
    s, e = PB.load_package()
    calls = e.CALLS
    result, graphs, cfg = DV.mined(), DV.graphs(), dict(DV.SETTINGS)
elif MODE == "real":
    sys.path.insert(0, os.path.join(TREE, "engine", "prebuilt"))
    import sgpminer as s
    import test_derived_value_rules as DV
    calls = None
    graphs, cfg = DV.graphs(), dict(DV.SETTINGS)
    result = s.mine(graphs, **cfg)
else:
    raise SystemExit("mode must be standin or real")

os.chdir(WORK)
with open("t.json", "wb") as fh:
    fh.write(OLD)


def save(path):
    if ROUTE == "R7":
        return s.save_result(result, graphs, path, **cfg)
    if ROUTE == "R8":
        return s.fca.save(graphs, result, path, intents=False, **cfg)
    raise SystemExit("route must be R7 or R8")


def chain_errnos(error):
    """The errno of the error and of each error it was raised from (cause or context), in order."""
    out, seen = [], set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        out.append(getattr(error, "errno", None))
        error = error.__cause__ or error.__context__
    return out


later = {"verify_stored": 0, "publish": 0}         # the stages after the writer: never entered after its failure


def counted(name, attr=None):
    """Counts entries to PUB's stage `attr` (default `name`) under `name`. Pass N (E-rc25-41): publication is
    _publish_replace (an ordinary save) or _publish_exclusive, both counted as "publish"."""
    attr = attr or name
    real = getattr(s._publish, attr)

    def stage(*a, **k):
        later[name] += 1
        return real(*a, **k)
    return mock.patch.object(s._publish, attr, stage)


writer_reached = None
errnos = []
soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
ctx = mock.patch.dict(sys.modules, {"sgpminer": s}) if MODE == "standin" else mock.patch.dict({})
refusal = is_error = None
with ctx:
    if calls is not None:
        calls.clear()
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, hard))
    try:
        with counted("verify_stored"), counted("publish", "_publish_replace"), counted("publish", "_publish_exclusive"):
            save("t.json")
    except BaseException as error:                         # noqa: BLE001  (report any class)
        refusal = "%s: %s" % (type(error).__name__, error)
        is_error = isinstance(error, s.Error)
        errnos = chain_errnos(error)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
    if calls is not None:
        writer_reached = any(c[0] in ("save_result", "fca_save_concept_set") for c in calls)
    else:
        writer_reached = refusal is not None and "write failed: " in refusal     # the engine's writer's own text
    with open("t.json", "rb") as fh:
        target_after = fh.read().decode("utf-8", "replace")
    entries = sorted(os.listdir("."))
    ok, ordinary_error = False, None
    try:
        save("ok.json")
        ok = os.path.getsize("ok.json") > 0
    except BaseException as error:                         # noqa: BLE001
        ordinary_error = "%s: %s" % (type(error).__name__, error)
print("F20 " + json.dumps(dict(mode=MODE, route=ROUTE, refusal=refusal, is_sgpminer_error=is_error,
                               writer_reached=writer_reached, errnos=errnos, later_stages=later,
                               target_after=target_after,
                               entries_after_failure=entries, ordinary_save_ok=ok, ordinary_error=ordinary_error)))
