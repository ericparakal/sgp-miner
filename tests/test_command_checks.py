# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Command, writer, launcher and reader checks. Stand-ins replace the engine; no compiled engine is loaded."""
import contextlib, hashlib, io, json, os, re, subprocess, sys, tempfile, types, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import cli  # noqa: E402
import engine_file_check as K  # noqa: E402
import graph_input  # noqa: E402
import result_writer  # noqa: E402
import streaming_interchange as si  # noqa: E402
from test_new_output_folder import Stream  # noqa: E402

REPLACED = "the output folder was moved or replaced during the run; no run record was written"
RAW = {"name": "raw", "vertex_attributes": ["label"], "edge_attributes": ["label"]}


def _compiled_engine_mapped():
    with open("/proc/self/maps") as f:
        return "_sgpminer.cpython" in f.read()


# tests/run_tests.py loads the selected engine before it finds these stand-in tests. Then "no compiled engine is mapped"
# can't be shown (it was mapped before this module was imported), and the check is left out, as in
# test_python_boundary; the stand-in tests themselves never load an engine.
PRELOADED = _compiled_engine_mapped() if sys.platform.startswith("linux") else None   # elsewhere the checks are skipped


def no_engine():
    if not sys.platform.startswith("linux"):
        raise unittest.SkipTest("Linux only: this check reads /proc/self/maps")
    if not PRELOADED:
        assert not _compiled_engine_mapped(), "a compiled engine is mapped"


_ENGINE_FUNCTIONS = {}
_CONTRACT_FUNCTIONS = ("_read_save", "_Route", "_ABSENT", "_SAVE_SETTINGS", "_SETTINGS_NOT_DICT",
                       "_ATTRIBUTED_RESULT", "_snap_dict", "_through_proc", "_destination",
                       "_READBACK", "_publish", "_native_save",
                       "_jchunks", "_result_document",       # the streaming writer's one text writer and document (Pass A)
                       "_r",                                  # Pass C: RULES (R19: the one spelling table of each setting)
                       "_spelling")                           # Pass D: the one spelling check-and-refuse (N4)


def engine_package_functions():
    """The engine package's own pure-Python save-contract functions that the writers call, taken once from a private copy
    of the package loaded with the stand-in `_sgpminer` of test_python_boundary: no compiled engine is loaded. The
    `sgpminer` modules and sys.path found before are put back, and the private copy is removed once it is imported."""
    if not _ENGINE_FUNCTIONS:
        import shutil
        import test_python_boundary as PB
        saved = {k: v for k, v in sys.modules.items() if k == "sgpminer" or k.startswith("sgpminer.")}
        path = list(sys.path)
        s = None
        try:
            s, e = PB.load_package()
            assert e.__file__.endswith("_sgpminer.py") and s._sgpminer is e, "the stand-in is not the module in use"
            _ENGINE_FUNCTIONS.update((name, getattr(s, name)) for name in _CONTRACT_FUNCTIONS)
        finally:
            for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")]:
                del sys.modules[k]
            sys.modules.update(saved)
            sys.path[:] = path
            if s is not None:
                shutil.rmtree(os.path.dirname(os.path.dirname(s.__file__)), ignore_errors=True)
    return dict(_ENGINE_FUNCTIONS)


class StandInError(RuntimeError):
    """The refusal class of a stand-in engine package that gives none."""


def engine_route_stand_in(native, **more):
    """A stand-in engine package for the engine-writer route fed placeholder results: its checks are not run here (its
    `_read_save` returns a request holding the inputs it was given, with the path's parent, name and gzip rule
    from the package's own functions). `_native_save(req, exclusive, dir_fd, unavailable)` runs the package's own
    compiled save through PUB (private folder, staging, publication, folder sync and removal by descriptor) with that
    compiled writer, called exactly as the engine package calls it (rc25)."""
    more.setdefault("Error", StandInError)
    functions = engine_package_functions()
    native_save = functions["_native_save"]

    def request(route, result, graphs, config, *a, path=None, **k):
        text = os.fspath(path) if path is not None else None
        parent, target = functions["_destination"](text) if text is not None else (None, None)
        return types.SimpleNamespace(result=result, graphs=graphs, engine_settings=config, path=text, parent=parent,
                                     target=target, gz=functions["_publish"].gz_flag(text) if text is not None else None,
                                     concept=False, intents=None, parent_fd=None)

    def save_native(req, exclusive=False, dir_fd=None, unavailable=functions["_publish"].STAGE_UNAVAILABLE):
        # The stored-file pass of a staged engine write is not under test here (placeholder results; it is tested with
        # the faithful stand-in in test_rc25_native_qualification and test_save_simplification_checks): this stand-in
        # accepts the staged file and gives no .gz length; everything else is the package's own compiled save (PUB).
        if not exclusive:                             # replace mode: the writer at the path, as before (v1.5 harness)
            return native(req.result, req.graphs, req.path, **req.engine_settings)
        scope = native_save.__globals__
        pub = scope["_publish"]
        saved, check = {k: scope[k] for k in ("_predict_content", "_sgpminer")}, pub.verify_stored
        scope.update(_predict_content=lambda req: 0, _sgpminer=types.SimpleNamespace(save_result=native))
        pub.verify_stored = lambda fd, expected, *a: "0" * 64          # Pass J: (gz, keep_raw)
        try:
            return native_save(req, exclusive, dir_fd, unavailable)
        finally:
            scope.update(saved)
            pub.verify_stored = check
    for name in ("_through_proc", "_READBACK", "_publish"):
        more.setdefault(name, functions[name])
    return types.SimpleNamespace(save_result=native, _snap_dict=functions["_snap_dict"], _Route=functions["_Route"],
                                 _spelling=functions["_spelling"],
                                 _read_save=request,
                                 _SETTINGS_NOT_DICT=functions["_SETTINGS_NOT_DICT"], _ATTRIBUTED_RESULT="",
                                 _SAVE_SETTINGS=(), _native_save=save_native, _r=functions["_r"], **more)


def stand_in_engine():
    """Only what the memory-saving writer reads from the engine package (its save-contract functions are the engine
    package's own pure-Python ones; see engine_package_functions)."""
    return types.SimpleNamespace(**engine_package_functions(),
                                 label_scheme_token=lambda s: ("raw", "v=[5:label];e=[5:label]"),
                                 _DEFAULTS={"objects": 0, "min_support": 20, "delta_threshold": 5,
                                            "max_pattern_number": 10000, "adjust_threshold": True, "max_graph_size": -1,
                                            "include_single_vertex": True, "support_universe": "scientific",
                                            "tie_rule": "fail", "label_scheme": None, "occurrences": False,
                                            "provenance": None, "object_id_scheme": None, "object_universe": None},
                                 RAW_LABEL_SCHEME=RAW)


def tiny_result():
    return {"patterns": [{"extent": [0], "delta": 1}], "arcs": [], "graph_patterns": [],
            "record": {"input_graphs": 1, "objects": 1, "object_universe": [0], "final_threshold": 1,
                       "engine_version": "x", "provenance": {}, "wall_seconds": 0.0, "diagnostics": {}}}


GRAPHS = [{"vertex_labels": ["A"], "edges": []}]
CFG = {"min_support": 1, "delta_threshold": 1, "max_pattern_number": 10}


class Folder(unittest.TestCase):
    def setUp(self):
        no_engine()
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name


class Publication(Folder):
    def streaming(self, path, exclusive, sizes=None):
        with mock.patch.dict(sys.modules, {"sgpminer": stand_in_engine()}):
            return si.save_result_streaming(tiny_result(), GRAPHS, path, label_scheme=RAW, exclusive=exclusive,
                                            report_bytes=None if sizes is None else sizes.append, **CFG)

    def test_exclusive_streaming_never_replaces_or_follows(self):
        path = os.path.join(self.root, "mining_result.json.gz")
        with open(path, "w") as fh:
            fh.write("OTHER")
        try:
            self.streaming(path, True)
            raised = False
        except FileExistsError:
            raised = True
        with open(path, "rb") as fh:                              # bytes: a replacement is compressed data
            self.assertEqual(fh.read(), b"OTHER", "an existing file was replaced")
        self.assertTrue(raised)
        target = os.path.join(self.root, "target")
        with open(target, "w") as fh:
            fh.write("KEEP")
        link = os.path.join(self.root, "linked.json.gz")
        os.symlink(target, link)
        with self.assertRaises(FileExistsError):
            self.streaming(link, True)
        with open(target, "rb") as fh:
            self.assertEqual(fh.read(), b"KEEP", "an existing file was replaced")
        names = sorted(os.listdir(self.root))                     # rc25, E-rc25-23: the staging files are removed
        self.assertEqual(names, ["linked.json.gz", "mining_result.json.gz", "target"], names)

    def test_exclusive_streaming_writes_a_new_name_and_reports_its_size(self):
        path = os.path.join(self.root, "new.json.gz")
        sizes = []
        digest = self.streaming(path, True, sizes)
        with open(path, "rb") as fh:
            data = fh.read()
        self.assertEqual((digest, sizes), (hashlib.sha256(data).hexdigest(), [len(data)]))
        self.assertEqual(os.listdir(self.root), ["new.json.gz"])

    def test_standalone_saves_still_replace_as_before(self):
        path = os.path.join(self.root, "r.json.gz")
        with open(path, "w") as fh:
            fh.write("OLD")
        digest = self.streaming(path, False)
        with open(path, "rb") as fh:
            self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), digest)

    def test_exclusive_engine_writer(self):
        written = []

        def native(result, graphs, path, **config):
            written.append((os.path.dirname(path), os.path.realpath(os.path.dirname(path))))
            with open(path, "wb") as fh:
                fh.write(b"native")
        engine = engine_route_stand_in(native, RAW_LABEL_SCHEME=RAW)
        path = os.path.join(self.root, "mining_result.json.gz")
        with mock.patch.object(result_writer, "SELECTED", "engine"):
            self.assertEqual(result_writer._write_result(engine, {}, [], path, {}, exclusive=True), ("engine", None, None))
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), b"native")
            with self.assertRaises(FileExistsError):
                result_writer._write_result(engine, {}, [], path, {}, exclusive=True)
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), b"native", "an existing file was replaced")
        names = sorted(os.listdir(self.root))       # the refused second publication's private folder is removed
        self.assertEqual(names, ["mining_result.json.gz"])                     # (by descriptor, never by name)
        self.assertEqual(len(written), 2)
        # descriptor-only (rc23): the writer is given the private folder's /proc/self/fd path, never a name in the
        # output folder; that folder is a new `.sgp-export-` folder inside it
        self.assertTrue(all(w.startswith("/proc/self/fd/") for w, _real in written))
        self.assertTrue(all(os.path.basename(real).startswith(".sgp-export-") for _w, real in written))
        self.assertTrue(all(real != self.root and os.path.dirname(real) == self.root for _w, real in written))


class Command(Folder):
    def run_command(self, record, *extra, during=None, writer="streaming"):
        self.input = os.path.join(self.root, "graphs.json")
        with open(self.input, "w", encoding="utf-8") as fh:
            json.dump([{"id": "g%d" % i, "vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]} for i in range(2)], fh)
        self.out = os.path.join(self.root, "out")

        def mine(graphs, **config):
            if during:
                during()
            return {"patterns": [{"support": 2, "delta": 2, "extent": [0, 1]}], "arcs": [], "graph_patterns": [],
                    "record": dict(record, label_scheme_token="raw")}

        def native(result, graphs, path, **config):
            with open(path, "wb") as fh:                # Pass N: as the engine's WriteFile (std::ofstream, truncate)
                fh.write(b"native")

        def streaming_at(req, exclusive, report_bytes, dir_fd):
            path = req.path                             # the request holds the path (step 0)
            assert exclusive is True and req.tag == "request"      # the command's route (inside the held output folder)
            if dir_fd is None:                          # a new name only (a hard link; rc25: PUB publishes the real one)
                os.link(self._partial(b"streaming"), path)
            else:
                os.link(self._partial(b"streaming"), os.path.basename(path), dst_dir_fd=dir_fd)
            report_bytes(9)
            return hashlib.sha256(b"streaming").hexdigest()
        engine = engine_route_stand_in(native, mine=mine, enumerate_frequent=lambda *a, **k: {"patterns": []},
                                       RAW_LABEL_SCHEME="raw",
                                       _DEFAULTS={"include_single_vertex": True, "support_universe": "scientific",
                                                  "tie_rule": "fail"})
        out, err = Stream(), Stream()
        with mock.patch.dict(sys.modules, {"sgpminer": engine}), \
                mock.patch.object(si, "_streaming_request", lambda *a, path=None, **k: types.SimpleNamespace(tag="request", path=path)), \
                mock.patch.object(si, "_save_streaming", streaming_at), \
                mock.patch.object(result_writer, "SELECTED", writer), \
                mock.patch.object(cli, "engine_graphs", return_value=[]), \
                mock.patch.object(cli, "effective_regime", return_value={"derived": False, "reason": "stand-in"}), \
                mock.patch.object(cli, "_engine_artifact", return_value={}), \
                mock.patch.object(cli.engine_file_check, "_check_loaded_engine", return_value={}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--input", self.input, "--min-support", "1", "--delta", "1", "--output", self.out, *extra])
        return code, out.getvalue(), err.getvalue()

    def _partial(self, data):
        fd, p = tempfile.mkstemp(dir=self.root)
        os.write(fd, data)
        os.close(fd)
        self.addCleanup(lambda: os.path.exists(p) and os.unlink(p))
        return p

    def record(self):
        with open(os.path.join(self.out, "run_record.json"), encoding="utf-8") as fh:
            return json.load(fh)


class FolderIdentity(Command):
    def test_a_replaced_output_folder_is_never_used(self):
        moved = os.path.join(self.root, "moved")

        def swap():
            os.rename(self.out, moved)
            os.mkdir(self.out)
        code, _, err = self.run_command({"final_threshold": 1}, during=swap)
        self.assertEqual(os.listdir(moved), [], "a replaced output folder was used")
        self.assertEqual(os.listdir(self.out), [], "a replaced output folder was used")
        self.assertEqual(code, 1)
        self.assertIn(REPLACED, err)

    def test_a_link_put_in_place_of_the_output_folder_is_never_followed(self):
        elsewhere = os.path.join(self.root, "elsewhere")
        os.mkdir(elsewhere)

        def swap():
            os.rename(self.out, os.path.join(self.root, "moved"))
            os.symlink(elsewhere, self.out)
        code, _, err = self.run_command({"final_threshold": 1}, "--export-interchange", during=swap)
        self.assertEqual(os.listdir(elsewhere), [], "a replaced output folder was used")
        self.assertEqual(code, 1)
        self.assertIn(REPLACED, err)

    def test_an_unchanged_folder_is_used_as_before(self):
        for writer in ("streaming", "engine"):
            with self.subTest(writer=writer):
                code, _, err = self.run_command({"final_threshold": 1}, "--export-interchange", writer=writer)
                self.assertEqual((code, err), (0, ""))
                entry = self.record()["outputs"]["mining_result.json.gz"]
                self.assertEqual(entry, {"sha256": hashlib.sha256(b"streaming").hexdigest(), "bytes": 9}
                                 if writer == "streaming" else {"sha256": None, "bytes": None})
                os.rename(self.out, os.path.join(self.root, "done_" + writer))

    def test_a_late_interchange_name_is_not_replaced(self):
        for writer in ("streaming", "engine"):
            with self.subTest(writer=writer):
                def add():
                    with open(os.path.join(self.out, "mining_result.json.gz"), "x") as fh:
                        fh.write("OTHER")
                code, _, err = self.run_command({"final_threshold": 1}, "--export-interchange", during=add, writer=writer)
                self.assertEqual(code, 1)
                with open(os.path.join(self.out, "mining_result.json.gz")) as fh:
                    self.assertEqual(fh.read(), "OTHER", "an existing file was replaced")
                self.assertFalse(os.path.exists(os.path.join(self.out, "run_record.json")))
                os.rename(self.out, os.path.join(self.root, "late_" + writer))


class Regime(Command):
    def test_the_requested_delta_is_never_recorded_as_effective(self):
        code, _, _ = self.run_command({})                               # no final threshold in the run's record
        self.assertEqual(code, 0)
        d = self.record()["delta"]
        self.assertIsNone(d["effective"], "the requested Delta was recorded as effective")
        self.assertIsNone(d["threshold_raised_above_requested"])

    def test_the_final_threshold_is_recorded(self):
        code, _, _ = self.run_command({"final_threshold": 3})
        d = self.record()["delta"]
        self.assertEqual((code, d["effective"], d["threshold_raised_above_requested"]), (0, 3, True))


class EngineBoundary(Folder):
    def test_a_package_link_leading_outside_the_selected_folder_is_refused(self):
        elsewhere = os.path.join(self.root, "elsewhere", "sgpminer")
        os.makedirs(elsewhere)
        so = os.path.join(elsewhere, "engine.bin")
        with open(so, "wb") as fh:
            fh.write(b"stand-in")
        chosen = os.path.join(self.root, "chosen")
        os.makedirs(chosen)
        os.symlink(elsewhere, os.path.join(chosen, "sgpminer"))
        module = types.SimpleNamespace(__file__=os.path.join(chosen, "sgpminer", "engine.bin"),
                                       __spec__=types.SimpleNamespace(origin=os.path.join(chosen, "sgpminer", "engine.bin")))
        try:
            K._check_loaded_engine(self.root, {K.MODULE: module}, {K.VARIABLE: chosen})
            got = None
        except K._EngineFileError as e:
            got = str(e)
        self.assertIsNotNone(got, "an engine outside the selected folder was accepted")  # wording not compared (RD v1.0 §0.2)


class Launcher(Folder):
    def launch(self, engine_dir):
        env = {"PATH": "/usr/bin:/bin", "SGP_MINER_ENGINE_DIR": engine_dir, "HOME": self.root, "TMPDIR": self.root}
        return subprocess.run([sys.executable, "-I", "-B", os.path.join(PKG, "bin", "sgp-miner"), "--validate-only",
                               "--input", "x.json"], capture_output=True, text=True, env=env, cwd=self.root, timeout=60)

    def test_messages_show_no_path_or_exception_text(self):
        empty = os.path.join(self.root, "PRIVATE_EMPTY")
        os.mkdir(empty)
        r = self.launch(empty)
        self.assertEqual(r.returncode, 2)
        # Pass C (duplication audit): the folder is refused once, by engine_file_check (no extension module)
        self.assertTrue(r.stderr.startswith("sgp-miner: the engine could not be imported from the selected engine folder.\n"))
        self.assertNotIn("PRIVATE_EMPTY", r.stderr)
        broken = os.path.join(self.root, "PRIVATE_BROKEN")
        os.makedirs(os.path.join(broken, "sgpminer"))
        with open(os.path.join(broken, "sgpminer", "__init__.py"), "w") as fh:
            fh.write("raise ImportError('SECRET_DETAIL')\n")
        r = self.launch(broken)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.startswith("sgp-miner: the engine could not be imported from the selected engine folder.\n"))
        for hidden in ("PRIVATE", "SECRET_DETAIL", "Traceback"):
            self.assertNotIn(hidden, r.stderr)

    def test_an_engine_imported_from_outside_the_folder_is_refused(self):
        outside = os.path.join(self.root, "PRIVATE_OUTSIDE", "sgpminer")
        os.makedirs(outside)
        with open(os.path.join(outside, "__init__.py"), "w") as fh:
            fh.write("")
        chosen = os.path.join(self.root, "PRIVATE_CHOSEN")
        os.makedirs(chosen)
        os.symlink(outside, os.path.join(chosen, "sgpminer"))
        r = self.launch(chosen)                    # E1: refused before anything is imported (FILE_OUTSIDE, exit 2)
        self.assertEqual((r.returncode, r.stderr), (2, "\nENGINE ERROR\n  %s\n\nNothing was mined.\n" % K.FILE_OUTSIDE))


class InputDigest(Folder):
    def test_the_digest_is_of_the_parsed_bytes(self):
        path = os.path.join(self.root, "g.json")
        data = b'[{"id": "g", "vertex_labels": ["A"]}]'
        with open(path, "wb") as fh:
            fh.write(data)
        got = graph_input.read_graphs(path)                  # Pass D: graph_input has no second reader of the file
        self.assertEqual(got["input_sha256"], hashlib.sha256(data).hexdigest(), "the digest is not of the parsed bytes")

    def test_tve_digest_is_of_the_bytes_the_engine_reader_parsed(self):
        path = os.path.join(self.root, "g.tve")
        data = b"t # 0\nv 0 1\n"
        with open(path, "wb") as fh:
            fh.write(data)
        seen = []
        engine = types.SimpleNamespace(_read_tve_bytes=lambda b: seen.append(b) or [{"vertex_labels": ["1"], "edges": []}],
                                       read_graph_file=lambda p: self.fail("the path was read again"), Error=RuntimeError)
        with mock.patch.dict(sys.modules, {"sgpminer": engine}):
            got = graph_input.read_graphs(path)
        self.assertEqual((seen, got["input_sha256"]), ([data], hashlib.sha256(data).hexdigest()))

    def test_a_path_with_a_nul_gives_the_fixed_message(self):
        with self.assertRaises(graph_input.GraphInputError) as e:
            graph_input.read_json("a\x00b")
        self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)


if __name__ == "__main__":
    unittest.main()
