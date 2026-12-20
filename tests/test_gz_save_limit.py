# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The size limit for .gz saves with the engine's writer (sgpminer.save_result and sgpminer.fca.save).

The engine's .gz writer passes sizes to zlib as 32-bit values, so a text of 2^32 bytes or more is refused before the target
is touched. rc23: a predictable save (sgpminer.save_result; fca.save without intents) is refused from its predicted text
length before the writer is called (no measuring copy); a concept set with intents (fca.save's default, no prediction)
keeps the measuring copy, written uncompressed in the save's own private folder (mode 700) beside the target. No engine is loaded and no large file is made: a stand-in `_sgpminer` writes a text of a chosen size, and each
test lowers the one limit constant, `sgpminer._GZ_SAVE_LIMIT`. Every test proves that no compiled engine is loaded."""
import gzip, importlib, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_python_boundary as _iso  # noqa: E402  (stand-in isolation: the sgpminer modules are put back afterwards)
setUpModule, tearDownModule = _iso.module_isolation()
SRC = os.path.join(os.path.dirname(HERE), "engine", "prebuilt", "sgpminer")
MESSAGE = "the result is too large to save as a compressed (.gz) file; save it without .gz"
LIMIT = 64                                            # the lowered limit used by the tests

STANDIN = '''
import os
import standin_engine_writer as _W
CALLS = []
class Error(RuntimeError): pass
class TieUnresolvedError(Error): pass
class ResourceError(Error): pass
ENGINE_VERSION = "stand-in"
def _write(name, path, write):
    st = os.lstat(path) if os.path.lexists(path) else None
    shown = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path)) \
        if path.startswith("/proc/self/fd/") else path  # a private copy: the folder reached (Pass N: the entry by its
                                                        # name; it is a link to the unnamed staged file, E-rc25-41)
    folder = os.stat(os.path.dirname(path)).st_mode & 0o777                          # the folder written into
    CALLS.append((name, shown, None if st is None else oct(st.st_mode & 0o777), oct(folder)))
    write(path)                                       # the faithful writer (tests/standin_engine_writer.py)
def save_result(result, graphs, path, **config):
    _write("save_result", path, lambda p: _W.save_result(result, graphs, p, Error, **config))
def fca_save_concept_set(graphs, result, intents, path, **config):
    _write("fca_save_concept_set", path, lambda p: _W.fca_save_concept_set(graphs, result, intents, p, Error, **config))
def fca_load_concept_set(path):                      # the loader a concept set with intents is checked by (not a write)
    return _W.fca_load_concept_set(path, Error)
def label_scheme_token(scheme):                       # the save request's one token cross-check
    return _W.label_scheme_token(scheme, Error)
def _no(*a, **k):
    raise AssertionError("not expected")
for _n in ("read_graph_file", "pattern_id", "canonical_serialization", "contains_pattern",
           "find_occurrences", "load_result", "maximal_elements", "enumerate_frequent", "compute_intents", "mine",
           "fca_build", "fca_concept_incidence", "fca_equivalence_classes", "fca_full_lattice"):
    globals()[_n] = _no
'''


def engine_not_loaded():
    _iso.engine_not_loaded()                          # the shared proof (test_python_boundary)


def load_package(where):
    pkg = os.path.join(where, "sgpminer")
    os.mkdir(pkg)
    for name in ("__init__.py", "fca.py", "orchestration.py", "_rules.py", "_loadsplit.py", "_load.py", "_publish.py"):
        shutil.copy(os.path.join(SRC, name), pkg)
    with open(os.path.join(pkg, "_sgpminer.py"), "w") as f:
        f.write(STANDIN)
    sys.path.insert(0, where)
    sys.dont_write_bytecode = True
    for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")]:
        del sys.modules[k]
    s = importlib.import_module("sgpminer")
    sys.path.remove(where)
    return s, sys.modules["sgpminer._sgpminer"]


GRAPHS = [{"vertex_labels": ["A"], "edges": []}]
RESULT = {"patterns": [{"extent": [0], "delta": 1}], "arcs": [], "graph_patterns": [],
          "record": {"objects": 1, "object_universe": [0], "final_threshold": 1, "engine_version": "x"}}


def text_size(name):
    """The uncompressed size of the text the faithful stand-in writer writes for RESULT on this route (the engine's
    writer receives the raw scheme and object_id_scheme ''; the concept set also the record's objects, and its record's
    provenance with the final threshold recorded, 'sgpminer.final_threshold', as fca.save sends it)."""
    import copy
    import standin_engine_writer as W
    recorded = copy.deepcopy(RESULT)
    rec = recorded["record"]
    rec["provenance"] = dict(rec.get("provenance") or {}, **{"sgpminer.final_threshold": str(rec["final_threshold"])})
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "t.json")
        if name == "save_result":
            W.save_result(RESULT, GRAPHS, path, ValueError, label_scheme=None, object_id_scheme="")
        else:
            W.fca_save_concept_set(GRAPHS, recorded, True, path, ValueError, objects=1, object_id_scheme="")
        return os.path.getsize(path)


class Base(unittest.TestCase):
    def setUp(self):
        engine_not_loaded()
        self.top = tempfile.mkdtemp()
        self.out = os.path.join(self.top, "out")
        self.tmp = os.path.join(self.top, "tmp")
        os.mkdir(self.out)
        os.mkdir(self.tmp)
        os.mkdir(os.path.join(self.top, "pkg"))
        self.s, self.e = load_package(os.path.join(self.top, "pkg"))
        self._old = tempfile.tempdir
        tempfile.tempdir = self.tmp                   # every private folder is made here, so leftovers can be seen
        self.assertEqual(self.s._GZ_SAVE_LIMIT, 1 << 32)
        self.s._GZ_SAVE_LIMIT = LIMIT

    def tearDown(self):
        tempfile.tempdir = self._old
        shutil.rmtree(self.top)
        engine_not_loaded()

    def routes(self):
        """(engine call name, save(path)) for both routes to the engine's writer."""
        s = self.s
        return [("save_result", lambda p: s.save_result(RESULT, GRAPHS, p)),
                ("fca_save_concept_set", lambda p: s.fca.save(GRAPHS, RESULT, p))]

    def size(self, n, name):
        """The limit is set so that the text the writer writes for this route is n bytes against the test limit LIMIT
        (the text itself is the real document, of a fixed size): the limit becomes size - n + LIMIT."""
        self.s._GZ_SAVE_LIMIT = text_size(name) - n + LIMIT
        self.e.CALLS.clear()

    def staged(self, path, call):
        """The engine's writer wrote into a private staging folder beside `path` (never the target itself)."""
        folder = os.path.dirname(call[1])
        return os.path.dirname(folder) == os.path.dirname(os.path.abspath(path)) and \
            os.path.basename(folder).startswith(".sgp-stage-")

    def published(self, path, name):
        import json
        with open(path, "rb") as f:
            raw = f.read()
        return json.loads(gzip.decompress(raw) if str(path).endswith(".gz") else raw)["kind"] == \
            ("mining-result" if name == "save_result" else "concept-set")

    def left(self):
        return os.listdir(self.tmp)

    def refused(self, save, path):
        with self.assertRaises(self.s.Error) as cm:
            save(path)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        return cm.exception


MEASURED = ("fca_save_concept_set",)                 # the routes tested here that keep the measuring copy (intents)


class Boundary(Base):
    def test_limit_minus_one_is_saved(self):
        for name, save in self.routes():
            path = os.path.join(self.out, name + ".json.gz")
            self.size(LIMIT - 1, name)
            try:
                save(path)
            except self.s.Error:
                self.fail("refused at limit - 1")
            calls = self.e.CALLS
            if name in MEASURED:                      # the measuring copy, then the staged write, in one private folder
                self.assertEqual(len(calls), 2, "the text was not written once to measure and once staged")
                self.assertTrue(self.staged(path, calls[0]) and not calls[0][1].endswith(".gz"))
                self.assertEqual(os.path.dirname(calls[0][1]), os.path.dirname(calls[1][1]))
            else:                                     # predicted length: written once, staged
                self.assertEqual(len(calls), 1, "a predictable save was written more than once")
            self.assertTrue(self.staged(path, calls[-1]), "the write was not into a staging folder beside it")
            self.assertTrue(calls[-1][1].endswith(".gz"))
            self.assertTrue(self.published(path, name))
            self.assertEqual(self.left(), [], "a temporary file was left")
            self.assertEqual(os.listdir(self.out), [os.path.basename(path)], "a staging folder was left")
            os.unlink(path)

    def test_refused_at_the_limit(self):
        for name, save in self.routes():
            self.size(LIMIT, name)
            path = os.path.join(self.out, name + ".json.gz")
            self.refused(save, path)
            self.assertFalse(os.path.lexists(path), "not refused at the limit: the target was made")

    def test_refused_just_above_the_limit(self):
        for name, save in self.routes():
            for n in (LIMIT + 1, 3 * LIMIT):
                self.size(n, name)
                path = os.path.join(self.out, name + ".json.gz")
                self.refused(save, path)
                self.assertFalse(os.path.lexists(path))
                self.assertEqual(self.left(), [])

    def test_default_limit_is_two_to_the_32(self):
        s, _ = load_package(tempfile.mkdtemp(dir=self.top))
        self.assertEqual(s._GZ_SAVE_LIMIT, 4294967296)
        self.assertEqual(s._GZ_SAVE_LIMIT, 1 << 32)


class Order(Base):
    def test_refusal_comes_before_the_writer_reaches_the_target(self):
        for name, save in self.routes():
            self.size(LIMIT, name)
            path = os.path.join(self.out, name + ".json.gz")
            self.refused(save, path)
            targets = [c for c in self.e.CALLS if c[1] == path]
            if targets:
                self.fail("the engine's writer reached the target before the refusal")
            if name in MEASURED:                      # only the uncompressed measuring copy was written
                self.assertEqual(len(self.e.CALLS), 1)
                self.assertEqual(self.e.CALLS[0][0], name)
                self.assertFalse(self.e.CALLS[0][1].endswith(".gz"))
            else:                                     # refused from the predicted length: the writer was never called
                self.assertEqual(self.e.CALLS, [])
            self.assertEqual(os.listdir(self.out), [], "something was left beside the target")

    def test_existing_target_untouched_on_refusal(self):
        for name, save in self.routes():
            path = os.path.join(self.out, name + ".json.gz")
            with open(path, "wb") as f:
                f.write(b"earlier file \x00\xff")
            os.chmod(path, 0o640)
            before = os.lstat(path)
            self.size(LIMIT, name)
            self.refused(save, path)
            after = os.lstat(path)
            with open(path, "rb") as f:
                data = f.read()
            if data != b"earlier file \x00\xff" or (before.st_ino, before.st_mtime_ns, before.st_mode) != \
                    (after.st_ino, after.st_mtime_ns, after.st_mode):
                self.fail("target changed on refusal")

    def test_existing_target_replaced_only_on_success(self):
        for name, save in self.routes():
            path = os.path.join(self.out, name + ".json.gz")
            with open(path, "wb") as f:
                f.write(b"earlier")
            self.size(LIMIT - 1, name)
            save(path)
            self.assertTrue(self.published(path, name))

    def test_engine_error_in_the_private_write_is_raised_unchanged_and_target_untouched(self):
        def broken(name, path, write):
            self.e.CALLS.append((name, path, None))
            raise self.e.Error("engine said no")
        self.e._write = broken
        for name, save in self.routes():
            self.size(1, name)
            path = os.path.join(self.out, name + ".json.gz")
            with self.assertRaises(self.s.Error) as cm:
                save(path)
            self.assertEqual(str(cm.exception), "engine said no")
            self.assertEqual(len(self.e.CALLS), 1)
            self.assertFalse(os.path.lexists(path))
            self.assertEqual(self.left(), [])


class Cleanup(Base):
    def test_no_temporary_file_is_left(self):
        for name, save in self.routes():
            for n in (0, LIMIT - 1, LIMIT, LIMIT + 1):
                self.size(n, name)
                path = os.path.join(self.out, "%s_%d.json.gz" % (name, n))
                try:
                    save(path)
                except self.s.Error:
                    pass
                if self.left():
                    self.fail("a temporary file was left behind")

    def test_private_file_is_mode_600_in_a_new_folder(self):
        # rc23: the measuring copy (concept sets with intents only) is written in the save's own new private folder,
        # mode 700, beside the target; nothing else can enter it, and it is removed with the folder
        for name, save in self.routes():
            if name not in MEASURED:
                continue
            self.size(1, name)
            save(os.path.join(self.out, name + ".json.gz"))
            private = self.e.CALLS[0]
            self.assertIsNone(private[2], "the measuring copy's name existed before the writer")
            self.assertEqual(private[3], "0o700")
            folder = os.path.dirname(private[1])
            self.assertEqual(os.path.dirname(folder), self.out)
            self.assertTrue(os.path.basename(folder).startswith(".sgp-stage-"))
            self.assertFalse(os.path.lexists(folder), "the private folder was left")


class Message(Base):
    def test_message_is_fixed_and_shows_no_values_or_paths(self):
        for name, save in self.routes():
            self.size(LIMIT + 7, name)
            path = os.path.join(self.out, name + ".json.gz")
            err = self.refused(save, path)
            text = str(err)
            self.assertIs(type(err), self.s.Error)
            for v in (str(LIMIT), str(LIMIT + 7), "4294967296", path, self.tmp, self.top):
                self.assertNotIn(v, text)


class PlainSaves(Base):
    def test_plain_saves_are_not_refused_or_checked(self):
        for name, save in self.routes():
            for suffix in (".json", ".GZ", ".gz.json", "_gz", ".tgz.txt"):
                for n in (LIMIT, 5 * LIMIT, LIMIT - 1):
                    self.size(n, name)
                    path = os.path.join(self.out, "%s_%d%s" % (name, n, suffix))
                    try:
                        save(path)
                    except self.s.Error as e:
                        self.fail("a plain save was refused: %s" % e)
                    calls = self.e.CALLS
                    if len(calls) != 1 or not self.staged(path, calls[0]):
                        self.fail("a plain save did not go straight to the writer (staged beside its target)")
                    self.assertTrue(self.published(path, name))
            self.assertEqual(self.left(), [])

    def test_gz_rule_is_the_engines(self):
        # rc23 (E33): one rule on the path's file-system bytes, the engine's IsGzipPath (longer than 3, ending ".gz");
        # a name that is not UTF-8 is compressed like any other (a NUL is refused before, at step 0)
        g = self.s._publish.gz_flag
        self.assertTrue(g("a.gz") and g("x/y.json.gz") and g("é.gz") and g("a\udc80.gz"))
        self.assertFalse(g(".gz") or g("a.GZ") or g("a.gz ") or g("gz") or g("x/.gz"[2:]))

    def test_path_objects_and_three_byte_names(self):
        import pathlib
        for name, save in self.routes():
            self.size(LIMIT, name)
            path = pathlib.Path(self.out) / (name + ".json.gz")
            self.refused(save, path)
            self.assertFalse(path.exists())
            cwd = os.getcwd()
            os.chdir(self.out)
            try:
                self.size(LIMIT, name)
                save(".gz")                           # three bytes: the engine does not compress it
                self.assertEqual(len(self.e.CALLS), 1)
                self.assertTrue(self.staged(os.path.join(self.out, ".gz"), self.e.CALLS[0]))
                with open(os.path.join(self.out, ".gz"), "rb") as f:
                    self.assertEqual(f.read(1), b"{")         # written as plain text
            finally:
                os.chdir(cwd)
            os.unlink(os.path.join(self.out, ".gz"))


if __name__ == "__main__":
    unittest.main()
