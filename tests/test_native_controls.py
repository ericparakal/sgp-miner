# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine: the engine the package would use is loaded (the bundled build, or the folder
named by SGP_MINER_ENGINE_DIR). Small fixed inputs only. Every test checks, at its start and end, that the engine in this
process was loaded from that folder (the resolved path of the mapped extension).

- The loader-check fixtures are native-valid: the real loaders read them.
- A genuine one-vertex mining boundary: include_single_vertex is honoured.
- Native failures: a staging folder that cannot be made is the system's own error; a failed native write (a full file
  system simulated by the file-size limit RLIMIT_FSIZE, for any user) is an error, and a native exception unwinds, leaving a usable interpreter,
  also when it is raised inside a block that runs without the interpreter lock; that lock is released during a call.
- When SGP_MINER_EXPECTED_ENGINE_SHA256 is set, the mapped engine file must have that SHA-256.
- The memory-saving writer writes a result with occurrences byte for byte as the engine's writer does.
- The stand-in test modules, run after the real engine is loaded, leave it in place.
- Linux only (the checks read /proc/self/maps): elsewhere every test is skipped."""
import gzip, hashlib, os, shutil, sys, tempfile, threading, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(PKG, "lib"), HERE]
import engine_file_check  # noqa: E402
# The engine folder the package's commands and runner would use: the bundled one, or SGP_MINER_ENGINE_DIR when it is set.
PREBUILT = engine_file_check._select_engine_dir(PKG)[0]
sys.path.insert(0, PREBUILT)
import sgpminer  # noqa: E402

RAW = sgpminer.RAW_LABEL_SCHEME


def loaded_from_here():
    found = engine_file_check._mapped_engine_files()   # the runner's sealed copy counts as the file it was checked at
    assert len(found) == 1 and found[0].startswith(os.path.realpath(PREBUILT) + os.sep), "not the selected engine"
    assert sys.modules["sgpminer._sgpminer"].__file__ and os.path.realpath(
        sys.modules["sgpminer._sgpminer"].__file__) == found[0], "the loaded module is not the mapped file"
    expected = os.environ.get("SGP_MINER_EXPECTED_ENGINE_SHA256")
    if expected:
        with open(found[0], "rb") as fh:
            assert hashlib.sha256(fh.read()).hexdigest() == expected, "not the expected engine"


def path_graph(*labels):
    return {"vertex_labels": list(labels), "edges": [[i, i + 1, "e"] for i in range(len(labels) - 1)]}


SMALL = [path_graph("A", "B", "C"), path_graph("A", "B"), path_graph("C", "D"), path_graph("A", "B"), path_graph("A", "B")]
CFG = dict(min_support=2, delta_threshold=1, max_pattern_number=1000)


class Base(unittest.TestCase):
    def setUp(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("Linux only: these tests read /proc/self/maps")
        loaded_from_here()
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)
        loaded_from_here()

    def write(self, name, data):
        p = os.path.join(self.dir, name)
        with open(p, "wb") as fh:
            fh.write(data)
        return p


class NativeFixtures(Base):
    def test_the_result_fixture_is_read_by_the_real_loader(self):
        import test_load_result_checks as R
        raw = R.finish(R.valid_doc())
        for name, data in (("r.json", raw), ("r.json.gz", gzip.compress(raw))):
            with self.subTest(file=name):
                r = sgpminer.load_result(self.write(name, data))
                self.assertEqual([p["extent"] for p in r["patterns"]], [[0, 2], [2]])
                self.assertEqual(r["record"]["object_universe"], [0, 2, 3])
                self.assertEqual(r["graph_patterns"][0]["canonical"], R.CANONICAL_AB)

    def test_the_concept_set_fixture_is_read_by_the_real_loader(self):
        import test_fca_load_checks as F
        raw = F.finish(F.valid_doc())
        for name, data in (("c.json", raw), ("c.json.gz", gzip.compress(raw))):
            with self.subTest(file=name):
                c = sgpminer.fca.load(self.write(name, data))
                self.assertEqual([k["extent"] for k in c.concepts], [[0, 1], [0]])
                self.assertEqual((c.has_intents, c.universe_declaration), (True, F.DECLARATION))


class SingleVertex(Base):
    GRAPHS = [{"vertex_labels": ["A"], "edges": []}, {"vertex_labels": ["A"], "edges": []},
              {"vertex_labels": ["B"], "edges": []}, {"vertex_labels": ["A"], "edges": []}]

    def single(self, **setting):
        r = sgpminer.mine(self.GRAPHS, min_support=2, delta_threshold=1, max_pattern_number=1000, **setting)
        return [g["vertex_labels"] for g in r["graph_patterns"] if len(g["vertex_labels"]) == 1]

    def test_include_single_vertex_is_honoured(self):
        self.assertEqual(self.single(), [["A"]])
        self.assertEqual(self.single(include_single_vertex=True), [["A"]])
        self.assertEqual(self.single(include_single_vertex=False), [],
                         "single-vertex patterns returned with include_single_vertex=False")


class NativeFailures(Base):
    def ticks_during(self, work):
        """Another thread counts while `work` runs in this one: the interpreter lock is held and released as it should be."""
        count, stop = [0], threading.Event()

        def tick():
            while not stop.is_set():
                count[0] += 1
                time.sleep(0.0005)
        t = threading.Thread(target=tick)
        t.start()
        try:
            for _ in range(20):
                work()
        finally:
            stop.set()
            t.join(10)
        self.assertFalse(t.is_alive())
        self.assertGreater(count[0], 0)

    def test_a_failed_native_write_is_an_error_and_the_interpreter_stays_usable(self):
        # Two distinct failures, neither needing a device or permissions that root would bypass:
        # (1) before staging: the private staging folder cannot be made beside the target (a permission failure injected
        #     at that one mkdir) -> the operating system's own error, not sgpminer.Error, with its errno; nothing made;
        # (2) after staging: the engine's writer fails as on a full file system (the file-size limit RLIMIT_FSIZE binds
        #     every user, root included; SIGXFSZ ignored) -> sgpminer.Error from the writer itself (no later stage ran).
        import errno, resource, signal
        from unittest import mock
        pub = sgpminer._publish
        r = sgpminer.mine(SMALL, **CFG)
        old = b"OLD TARGET CONTENT\n"
        real_mkdir = os.mkdir
        refusals = []

        def refused_mkdir(name, *a, **k):
            if k.get("dir_fd") is not None and str(name).startswith(".sgp-stage-"):
                refusals.append(name)
                raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), name)
            return real_mkdir(name, *a, **k)
        engine = sgpminer._sgpminer
        writers = {"save_result": engine.save_result, "fca_save_concept_set": engine.fca_save_concept_set}

        def watched(name, raised):
            def call(*a, **k):
                try:
                    return writers[name](*a, **k)
                except BaseException as e:                              # the writer's own failure, recorded
                    raised.append(e)
                    raise
            return call
        for route in (lambda p: sgpminer.save_result(r, SMALL, p, **CFG), lambda p: sgpminer.fca.save(SMALL, r, p, True, **CFG)):
            target = self.write("t.json", old)
            del refusals[:]
            with mock.patch.object(pub.os, "mkdir", refused_mkdir):                  # (1) before staging
                with self.assertRaises(OSError) as cm:
                    route(target)
            self.assertEqual(len(refusals), 1, "the injected refusal of the staging folder was not reached")
            self.assertEqual(cm.exception.filename, refusals[0])                     # this very refusal
            self.assertNotIsInstance(cm.exception, sgpminer.Error)
            self.assertIn(cm.exception.errno, (errno.EACCES, errno.EPERM, errno.EROFS))
            self.assertEqual(os.listdir(self.dir), ["t.json"], "a staging folder was left")
            with open(target, "rb") as fh:
                self.assertEqual(fh.read(), old, "the existing target was changed")
            later, raised = [], []                                                   # (2) after staging
            counted = [mock.patch.object(pub, n, (lambda f, n=n: lambda *a, **k: later.append(n) or f(*a, **k))(getattr(pub, n)))
                       for n in ("verify_stored", "_publish_replace", "_publish_exclusive")]
            counted += [mock.patch.object(engine, n, watched(n, raised)) for n in writers]
            soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
            handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            try:
                for c in counted:
                    c.start()
                resource.setrlimit(resource.RLIMIT_FSIZE, (256, hard))   # above the old target, below any document
                with self.assertRaises(sgpminer.Error) as cm:
                    route(target)
            finally:
                resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
                signal.signal(signal.SIGXFSZ, handler)
                for c in counted:
                    c.stop()
            self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
            self.assertEqual(len(raised), 1, "the engine's writer did not fail")
            self.assertIs(cm.exception, raised[0], "the refusal is not the writer's own failure")
            self.assertEqual(later, [], "a stage after the writer ran: the refusal is not the writer's own")
            with open(target, "rb") as fh:
                self.assertEqual(fh.read(), old, "the existing target was changed")
            self.assertEqual(os.listdir(self.dir), ["t.json"], "a staging entry was left")
            self.ticks_during(lambda: sgpminer.mine(SMALL, **CFG))
            ok = os.path.join(self.dir, "ok.json")
            route(ok)                                                   # an ordinary save still works afterwards
            self.assertGreater(os.path.getsize(ok), 0)
            os.unlink(ok)
            os.unlink(target)

    def test_a_native_exception_unwinds_and_the_interpreter_stays_usable(self):
        import test_load_result_checks as R
        doc = R.valid_doc()
        doc["mining_parameters"]["label_scheme"]["token"] = "not-the-token"   # passes the Python checks; the engine refuses
        for gp in doc["scientific"]["graph_patterns"]:                       # the IDs follow the stored token (Python check)
            gp["id"] = "SGP1.not-the-token." + gp["id"].rpartition(".")[2]
        p = self.write("bad.json", R.finish(doc))
        for _ in range(50):
            with self.assertRaises(sgpminer.Error) as e:
                sgpminer.load_result(p)
            self.assertTrue(str(e.exception))  # wording not compared (RD v1.0 §0.2)
        self.ticks_during(lambda: sgpminer.mine(SMALL, **CFG))
        self.assertEqual(len(sgpminer.load_result(self.write("good.json", R.finish(R.valid_doc())))["patterns"]), 2)


class LockAndErrors(Base):
    def test_the_lock_is_released_during_one_native_call(self):
        import json
        with open(os.path.join(HERE, "data", "generic_40.json"), encoding="utf-8") as fh:
            graphs = json.load(fh)["graphs"]
        config = dict(min_support=3, delta_threshold=2, max_pattern_number=100000)
        concepts = sgpminer.fca.build(graphs, sgpminer.mine(graphs, **config), True, **config)
        members = [sgpminer._snap_graphs(m, "pattern") for m in concepts.descriptions()]
        hosts = sgpminer._snap_graphs(graphs * 500, "graph")          # plain copies, made before the call
        count, stop, started = [0], threading.Event(), threading.Event()

        def tick():
            started.set()
            while not stop.is_set():
                count[0] += 1
                time.sleep(0.0005)
        t = threading.Thread(target=tick)
        t.start()
        try:
            started.wait(10)
            time.sleep(0.01)
            before, t0 = count[0], time.perf_counter()
            sgpminer._sgpminer.fca_concept_incidence(members, hosts)   # one binding call: no Python code runs inside it
            after, seconds = count[0], time.perf_counter() - t0
        finally:
            stop.set()
            t.join(10)
        self.assertFalse(t.is_alive())
        self.assertGreaterEqual(seconds, 0.05, "the call was too short to show the lock")
        self.assertGreaterEqual(after - before, 10, "the lock was not released during the native call")

    def test_native_errors_raised_without_the_lock_unwind(self):
        import test_fca_load_checks as F
        doc = F.valid_doc()
        doc["mining_parameters"]["label_scheme"]["token"] = "not-the-token"
        forged = self.write("forged.json", F.finish(doc))
        bad_scheme = {"name": "not valid!", "vertex_attributes": ["label"], "edge_attributes": ["label"]}
        for _ in range(20):
            with self.assertRaises(sgpminer.Error):
                sgpminer._sgpminer.fca_load_concept_set(forged)     # refused inside the loader's lock-free block
            with self.assertRaises(sgpminer.Error):
                sgpminer._sgpminer.mine(SMALL, label_scheme=bad_scheme, **CFG)   # refused inside mining's lock-free block
        self.assertEqual(len(sgpminer.mine(SMALL, **CFG)["patterns"]) > 0, True)
        good = self.write("good.json", F.finish(F.valid_doc()))
        self.assertEqual([k["extent"] for k in sgpminer.fca.load(good).concepts], [[0, 1], [0]])


class StreamingOccurrences(Base):
    def test_the_memory_saving_writer_writes_occurrences_as_the_engine_does(self):
        from streaming_interchange import save_result_streaming
        for graphs in (SMALL, [dict(g, vertex_sources=["s%d_%d" % (i, v) for v in range(len(g["vertex_labels"]))])
                               for i, g in enumerate(SMALL)]):
            r = sgpminer.mine(graphs, occurrences=True, **CFG)
            self.assertTrue(any(g["occurrences"] for g in r["graph_patterns"]))
            for name in ("o.json", "o.json.gz"):
                with self.subTest(name=name, sources="vertex_sources" in graphs[0]):
                    a, b = os.path.join(self.dir, "engine_" + name), os.path.join(self.dir, "stream_" + name)
                    sgpminer.save_result(r, graphs, a, label_scheme=RAW, **CFG)
                    try:
                        save_result_streaming(r, graphs, b, label_scheme=RAW, **CFG)
                    except Exception as exc:
                        self.fail("the streaming bytes differ from the engine's: the writer refused (%s)" % type(exc).__name__)
                    with open(a, "rb") as fa, open(b, "rb") as fb:
                        self.assertEqual(hashlib.sha256(fb.read()).hexdigest(), hashlib.sha256(fa.read()).hexdigest(),
                                         "the streaming bytes differ from the engine's")


class FixtureIsolationWithRealEngine(Base):
    def test_stand_in_modules_leave_the_loaded_engine_in_place(self):
        import unittest as u
        package, engine = sys.modules["sgpminer"], sys.modules["sgpminer._sgpminer"]
        for name in ("test_private_copy_cleanup", "test_tve_read_checks", "test_python_boundary"):
            with self.subTest(module=name):
                from _selection import admit
                suite = u.defaultTestLoader.loadTestsFromName(name)
                r = u.TextTestRunner(stream=open(os.devnull, "w"), verbosity=0).run(admit(suite))
                self.assertTrue(r.wasSuccessful() and not r.skipped and r.testsRun > 0, (r.failures + r.errors)[:1])
                self.assertIs(sys.modules["sgpminer"], package, "the pre-loaded sgpminer module was lost")
                self.assertIs(sys.modules["sgpminer._sgpminer"], engine, "the pre-loaded sgpminer module was lost")
                loaded_from_here()


if __name__ == "__main__":
    unittest.main()
