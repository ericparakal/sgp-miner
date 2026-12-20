# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks on an explicitly empty object selection, whole-number and path reads, the memory-saving writer's graphs and
arcs, private-copy cleanup, the launcher's exit code and corrected documents (stand-in engine; no compiled engine is
loaded, and the launcher's last lines run in a child process with a stand-in command).

Refusals use fixed text with no values and happen before any stand-in call; inputs that were accepted before reach the
stand-in as before."""
import importlib
import os, subprocess, sys, tempfile, unittest, warnings
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "lib")]
from test_python_boundary import Base, VALID_RESULT  # noqa: E402
import test_python_boundary as _iso  # noqa: E402
import test_rebind_checks as _rb  # noqa: E402
setUpModule, tearDownModule = _iso.module_isolation()

EMPTY = "the object selection is empty; give at least one object, or leave it out to use all graphs"
ARC_OUTSIDE = "an arc refers to a pattern that is not in the result"


def labelled(n=3):
    return [{"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]} for _ in range(n)]


class EmptyList(list):
    pass


class EmptyTuple(tuple):
    pass


class Recorder:
    """An object whose own methods record that they ran."""
    def __init__(self, ran):
        self.ran = ran

    def __iter__(self):
        self.ran.append("iter")
        return iter(())

    def __len__(self):
        self.ran.append("len")
        return 0


class ClassSpy:
    """Reports int as its class, and records that its __class__ was read."""
    def __init__(self, ran):
        self.ran = ran

    @property
    def __class__(self):
        self.ran.append("__class__")
        return int


class OtherIter(list):
    """Stores the run's graphs; its iteration gives other graphs of the same number."""
    def __iter__(self):
        return iter(_rb.others())


EXACT_EMPTY = ([], (), range(0), range(3, 3))


def outcome(call):
    """The class of the exception `call` raises, or None if it returns (wording not compared, RD v1.0 §0.2)."""
    try:
        call()
    except Exception as exc:
        return type(exc)
    return None


class Empty(Base):
    def refused_empty(self, call, why="the empty selection reached the stand-in"):
        self.e.CALLS.clear()
        self.assertEqual(outcome(call), self.s.Error, why)
        self.assertEqual(self.e.CALLS, [], why)

    def test_mining_routes_refuse_an_empty_selection(self):
        import sgp_miner_api
        for value in EXACT_EMPTY:
            for name, call in (("mine", lambda: self.s.mine(labelled(), object_universe=value, min_support=1)),
                               ("Miner", lambda: self.s.Miner(object_universe=value, min_support=1).mine(labelled())),
                               ("api", lambda: sgp_miner_api.mine(labelled(), object_universe=value, min_support=1)),
                               ("with objects", lambda: self.s.mine(labelled(), objects=2, object_universe=value))):
                with self.subTest(route=name, value=repr(value)):
                    self.refused_empty(call)

    def test_group_mining_refuses_before_reading_anything(self):
        for value in EXACT_EMPTY + (EmptyList(), EmptyTuple()):
            ran = []
            with self.subTest(value=repr(value)):
                self.refused_empty(lambda: self.s.orchestration.mine_by_group(labelled(), {}, object_universe=value),
                                   "not refused with no groups")
                # E-rc25-29: the second variant (a recording group key, a second fault) checked the order; removed

    def test_rebuild_routes_refuse_an_empty_selection(self):
        for value in EXACT_EMPTY + (EmptyList(), EmptyTuple()):
            for route, call in (("save_result", lambda c: self.s.save_result({"patterns": []}, labelled(),
                                                                             os.path.join(tempfile.gettempdir(), "x"), **c)),
                                ("compute_intents", lambda c: self.s.compute_intents(labelled(), {"patterns": []}, **c)),
                                ("Miner.intents", lambda c: self.s.Miner(**c).intents(labelled(), {"patterns": []})),
                                ("fca.build", lambda c: self.s.fca.build(labelled(), {"patterns": []}, **c)),
                                ("fca.save", lambda c: self.s.fca.save(labelled(), {"patterns": []},
                                                                       os.path.join(tempfile.gettempdir(), "y"), **c))):
                with self.subTest(route=route, value=repr(value)):
                    self.refused_empty(lambda: call({"object_universe": value}))
        self.refused_empty(lambda: self.s.compute_intents(labelled(), {"patterns": []}, object_universe=iter(())))

    def test_enumeration_refuses_an_empty_selection(self):
        for value in EXACT_EMPTY + (EmptyList(), EmptyTuple()):
            ran = []
            with self.subTest(value=repr(value)):
                # single fault (E-rc25-29): valid graphs, empty selection
                self.refused_empty(lambda: self.s.enumerate_frequent(labelled(), None, None, object_universe=value))

    def test_full_lattice_refuses_an_empty_declaration(self):
        for value in ([], (), range(0)):
            with self.subTest(value=repr(value)):
                self.refused_empty(lambda: self.s.fca.full_lattice([], 0, object_universe=value),
                                   "the empty declaration reached the stand-in")
        self.passed("fca_full_lattice", self.s.fca.full_lattice, [], 0)                    # no declaration: as before

    def test_non_empty_selections_reach_the_stand_in_unchanged(self):
        for value in ([1, 0], (1,), range(2), range(1, -1, -1), [2]):
            with self.subTest(value=repr(value)):
                self.e.CALLS.clear()
                outcome(lambda: self.s.mine(labelled(), object_universe=value, min_support=1))
                self.assertEqual(self.engine_calls()[0], ["mine"], "a valid selection was refused")
                sent = self.engine_calls()[1][0][2]["object_universe"]
                self.assertEqual((type(sent), list(sent)), (type(value), list(value)))
        for config in ({}, {"object_universe": None}, {"objects": 0}, {"objects": 2}):
            with self.subTest(config=sorted(config)):
                self.e.CALLS.clear()
                self.s.mine(labelled(), min_support=1, **config)
                self.assertEqual(self.engine_calls()[0], ["mine"], "a selection that was left out was refused")
                self.assertNotIn("object_universe", self.engine_calls()[1][0][2])
        self.e.CALLS.clear()
        self.s.enumerate_frequent(labelled(5), None, None, object_universe=[1, 0])
        self.assertEqual(self.engine_calls()[1][0][2], {"objects": 2})


class EmptyWriter(_rb.Routes):
    def test_the_memory_saving_writer_refuses_an_empty_selection(self):
        for value in EXACT_EMPTY + (EmptyList(),):
            with self.subTest(value=repr(value)):
                got = outcome(lambda: self.streamed(self.run_result(), _rb.graphs(), **dict(_rb.RUN, object_universe=value)))
                self.assertEqual(os.listdir(self.dir), [], "a file was written")
                self.assertEqual(got, self.si.InterchangeError)
        self.streamed(self.run_result(), _rb.graphs(), **dict(_rb.RUN, object_universe=None))
        self.assertEqual(os.listdir(self.dir), ["s.json"])

    def test_an_arc_outside_the_patterns_is_refused(self):
        r = self.run_result()
        r["patterns"] = [{"extent": [0, 2], "delta": 1}, {"extent": [0], "delta": 1}]
        for arc in ([0, 2], [5, 0], [-1, 1]):
            r["arcs"] = [arc]
            with self.subTest(arc=arc):
                got = outcome(lambda: self.streamed(r, _rb.graphs(), **_rb.RUN))
                self.assertEqual(os.listdir(self.dir), [], "a file was written")
                self.assertEqual(got, self.si.InterchangeError)
        r["arcs"] = [[0, 1]]
        self.streamed(r, _rb.graphs(), **_rb.RUN)
        self.assertEqual(os.listdir(self.dir), ["s.json"])


class Reads(Base):
    def test_load_result_reads_the_path_text_once(self):
        ran = []

        class Path(str):
            def endswith(self, *a):
                ran.append("endswith")
                return str.endswith(self, *a)

            def __len__(self):
                ran.append("len")
                return str.__len__(self)
        out = self.s.load_result(Path(VALID_RESULT))
        self.assertEqual(ran, [], "the path's method ran")
        self.assertEqual(type(out), dict)                     # rc25 L-A: the result is built from the file itself
        self.assertNotIn("load_result", [c[0] for c in self.e.CALLS])


class Cleanup(Base):
    def test_a_close_failure_keeps_the_first_error(self):
        real_close, failed = os.close, []

        def close(fd):
            if not failed:
                failed.append(fd)
                raise OSError("the close failed")
            return real_close(fd)
        with mock.patch("os.fdopen", side_effect=OSError("the first error")), mock.patch("os.close", side_effect=close):
            with self.assertRaises(OSError) as cm:
                importlib.import_module(self.s.__name__ + "._load")._private_copy("x.json", lambda out: out.write(b"abc"), lambda p: self.fail("must not be called"), "copy-")
        self.assertEqual(cm.exception.args, ("the first error",), "the close error replaced the first error")
        real_close(failed[0])

    def test_a_moved_private_folder_is_reported(self):
        moved = []

        def call(path):
            folder = os.path.dirname(os.path.realpath(path))
            os.rename(folder, folder + ".moved")
            moved.append(folder + ".moved")
            return "done"
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            out = importlib.import_module(self.s.__name__ + "._load")._private_copy("x.json", lambda out: out.write(b"abc"), call, "copy-")
        self.assertEqual(out, "done")
        self.assertEqual([str(w.message) for w in seen], [importlib.import_module(self.s.__name__ + "._load").CLEANUP_NOTE], "no cleanup warning")
        self.assertEqual(os.listdir(moved[0]), [])                       # the copy itself was removed
        os.rmdir(moved[0])


LAUNCHER_CHILD = r'''
import io, sys, types
src = open(sys.argv[1], encoding="utf-8").read()
tail = src[src.index("\nfailed = False\n"):]
mode, bad = sys.argv[2], sys.argv[3] == "bad"
class Bad(io.TextIOBase):
    def writable(self):
        return True
    def write(self, s):
        return len(s)
    def flush(self):
        raise OSError("the reader has gone")
def main(**kw):
    print("x")
    if mode == "exit0":
        raise SystemExit(0)
    return 2 if mode == "code2" else 0
if bad:
    sys.stdout = Bad()
exec(compile(tail, "sgp-miner", "exec"), {"cli": types.SimpleNamespace(main=main), "sys": sys, "located": "test"})
'''


class Launcher(unittest.TestCase):
    def test_a_failed_flush_gives_exit_code_1(self):
        launcher = os.path.join(ROOT, "bin", "sgp-miner")
        for mode, want_good in (("code0", 0), ("code2", 2), ("exit0", 0)):
            for stream, want in (("good", want_good), ("bad", 1)):
                with self.subTest(mode=mode, stream=stream):
                    p = subprocess.run([sys.executable, "-I", "-B", "-c", LAUNCHER_CHILD, launcher, mode, stream],
                                       capture_output=True, text=True, timeout=60)
                    self.assertEqual(p.returncode, want, "exit code not %d" % want)


class Docs(unittest.TestCase):
    def text(self, rel):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    def test_the_corrected_statements(self):
        manual, changes = self.text("docs/MANUAL.md"), self.text("CHANGELOG.md")
        for doc, statement in ((manual, "As a setting, an empty list, tuple or range is refused on every route that takes "
                                        "it (\"the object selection is empty; give at least one object, or leave it out to "
                                        "use all graphs\")"),
                               (manual, "explicit `object_universe` lists are compared, in plain and `.gz` files, in the "
                                        "native tests"),
                               (changes, "An explicitly empty object selection is refused"),
                               (changes, "one byte of look-ahead"),
                               (self.text("INSTALL.md"), "this check is made before the engine is loaded, also for `bin/sgp-miner --version`")):
            self.assertIn(statement, doc, "statement missing")
        for rel, old in (("CHANGELOG.md", "It is for information only"), ("CHANGELOG.md", "never goes past the size limit"),
                         ("docs/OUTPUTS.md", "the regime executed"), ("docs/OUTPUTS.md", "as the engine serialized them"),
                         ("VERSION.md", "does not cover an explicit"), ("lib/streaming_interchange.py",
                                                                         "does not cover an explicit"),
                         ("docs/MANUAL.md", "does not cover an explicit"), ("lib/cli.py", "engine-effective")):
            self.assertNotIn(old, self.text(rel), "old statement present")


if __name__ == "__main__":
    unittest.main()
