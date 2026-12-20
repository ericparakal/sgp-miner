# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: the engine file check.

The engine is never loaded. The compiled module is a Python stand-in whose __file__ is an ordinary invented file, so
these tests check the file found at a module's path, exactly as the product does; they can't show which bytes ran.
"""
import contextlib, hashlib, importlib.machinery, io, json, os, re, sys, tempfile, types, unittest
import unittest.mock as mock

import cli
import engine_file_check as K
import streaming_interchange

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXED = (K.UNIDENTIFIED, K.OUTSIDE, K.SEVERAL, K.BUNDLED_MISMATCH)
# nothing may present the check as proof of which engine was loaded
CLAIM = re.compile(r"(verified|confirmed|proven|authenticated)\s+(engine|identity)|identity\s+(is\s+|was\s+)?"
                   r"(confirmed|verified|proven)|engine\s+(is\s+|was\s+)?(verified|confirmed|proven|authenticated)", re.I)


def module(path, origin="same"):
    """A stand-in for the loaded compiled module: only its __file__ and __spec__.origin matter here."""
    return types.SimpleNamespace(__file__=path, __spec__=types.SimpleNamespace(origin=path if origin == "same" else origin))


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = folder.name
        self.root = os.path.join(self.tmp, "package")              # an invented package folder
        self.bundled = os.path.join(self.root, "engine", "prebuilt", "sgpminer")
        self.user = os.path.join(self.tmp, "user_build")           # a user-built engine folder
        os.makedirs(self.bundled)
        os.makedirs(os.path.join(self.user, "sgpminer"))
        self.bundled_file = self.write(os.path.join(self.bundled, "engine_standin.bin"), b"bundled stand-in")
        self.user_file = self.write(os.path.join(self.user, "sgpminer", "engine_standin.bin"), b"user stand-in")

    def write(self, path, data):
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def expect(self, digest):
        self.write(os.path.join(self.root, "engine", "BUNDLED_ENGINE.sha256"), digest.encode() + b"  engine\n")

    @staticmethod
    def sha(path):
        return hashlib.sha256(open(path, "rb").read()).hexdigest()

    def check(self, path=None, env=None, extra=None, mod=None):
        modules = {K.MODULE: mod if mod is not None else module(path)}
        modules.update(extra or {})
        return K._check_loaded_engine(self.root, modules, {} if env is None else env)

    def refused(self, message, **kw):
        with self.assertRaises(K._EngineFileError) as ctx:
            self.check(**kw)
        self.assertTrue(str(ctx.exception))  # wording not compared (RD v1.0 §0.2)


class Accepted(Base):
    def test_user_built_engine_is_accepted_and_not_matched(self):
        got = self.check(self.user_file, env={K.VARIABLE: self.user})
        self.assertEqual(got, {"sha256": self.sha(self.user_file), "authorised_match": K.NOT_MATCHED})

    def test_user_built_engine_equal_to_the_bundled_digest_is_matched(self):
        self.expect(self.sha(self.user_file))
        self.assertEqual(self.check(self.user_file, env={K.VARIABLE: self.user})["authorised_match"], K.MATCHED)

    def test_a_bad_bundled_digest_file_doesnt_affect_a_user_built_engine(self):
        for text in ("not a digest", "", "A" * 64):
            with self.subTest(text=text):
                self.write(os.path.join(self.root, "engine", "BUNDLED_ENGINE.sha256"), text.encode())
                self.assertEqual(self.check(self.user_file, env={K.VARIABLE: self.user})["authorised_match"], K.NOT_MATCHED)

    def test_relative_variable_and_a_link_to_the_chosen_folder(self):
        link = os.path.join(self.tmp, "link_to_build")
        os.symlink(self.user, link)
        relative = os.path.relpath(link, os.getcwd())
        self.assertFalse(os.path.isabs(relative))
        got = self.check(os.path.join(link, "sgpminer", "engine_standin.bin"), env={K.VARIABLE: relative})
        self.assertEqual(got["sha256"], self.sha(self.user_file))

    def test_bundled_engine_matching_its_expected_digest(self):
        self.expect(self.sha(self.bundled_file))
        self.assertEqual(self.check(self.bundled_file), {"sha256": self.sha(self.bundled_file), "authorised_match": K.MATCHED})

    def test_extra_engine_files_that_are_not_loaded_are_ignored(self):
        self.write(os.path.join(self.user, "sgpminer", "other_python_version.bin"), b"not loaded")
        self.assertEqual(self.check(self.user_file, env={K.VARIABLE: self.user})["sha256"], self.sha(self.user_file))

    def test_a_second_name_for_the_same_module_object_is_accepted(self):
        mod = module(self.user_file)
        got = self.check(env={K.VARIABLE: self.user}, mod=mod, extra={"_sgpminer": mod})
        self.assertEqual(got["authorised_match"], K.NOT_MATCHED)

    def test_no_folder_is_ever_listed(self):
        with mock.patch.object(K.os, "listdir", side_effect=AssertionError("listed")), \
                mock.patch.object(K.os, "scandir", side_effect=AssertionError("listed")):
            self.check(self.user_file, env={K.VARIABLE: self.user})


class Refused(Base):
    def test_no_compiled_module(self):
        with self.assertRaises(K._EngineFileError) as ctx:
            K._check_loaded_engine(self.root, {}, {K.VARIABLE: self.user})
        self.assertTrue(str(ctx.exception))  # wording not compared (RD v1.0 §0.2)

    def test_module_without_a_usable_path(self):
        for mod in (types.SimpleNamespace(), module(None), module(""), module(self.user_file, origin=None),
                    module(self.user_file, origin=self.bundled_file), types.SimpleNamespace(__file__=self.user_file)):
            with self.subTest(mod=mod):
                self.refused(K.UNIDENTIFIED, mod=mod, env={K.VARIABLE: self.user})

    def test_missing_file_or_not_a_regular_file(self):
        self.refused(K.UNIDENTIFIED, path=os.path.join(self.user, "sgpminer", "gone.bin"), env={K.VARIABLE: self.user})
        folder = os.path.join(self.user, "sgpminer", "a_folder")
        os.mkdir(folder)
        self.refused(K.UNIDENTIFIED, path=folder, env={K.VARIABLE: self.user})

    def test_unreadable_file(self):
        with mock.patch.object(K.os, "open", side_effect=PermissionError("stand-in")):      # the check's one open rule
            self.refused(K.UNIDENTIFIED, path=self.user_file, env={K.VARIABLE: self.user})

    def test_a_second_engine_from_another_file(self):
        other = self.write(os.path.join(self.tmp, "other.bin"), b"other")
        for extra in ({"_sgpminer": module(other)}, {"elsewhere._sgpminer": module(other)},
                      {"_sgpminer": types.SimpleNamespace()}):
            with self.subTest(extra=sorted(extra)):
                self.refused(K.SEVERAL, path=self.user_file, env={K.VARIABLE: self.user}, extra=extra)

    def test_a_loaded_package_outside_the_selected_folder(self):
        """Pass A (M8): the launcher's own package-location check is made once, here: the loaded `sgpminer` package's file
        must be inside the selected folder's package, as the engine module's must (a package without a file: not seen)."""
        env = {K.VARIABLE: self.user}
        outside = types.SimpleNamespace(__file__=os.path.join(self.bundled, "__init__.py"))
        self.refused(K.OUTSIDE, path=self.user_file, env=env, extra={"sgpminer": outside})
        inside = types.SimpleNamespace(__file__=os.path.join(self.user, "sgpminer", "__init__.py"))
        self.assertEqual(self.check(self.user_file, env=env, extra={"sgpminer": inside})["sha256"], self.sha(self.user_file))
        self.assertEqual(self.check(self.user_file, env=env, extra={"sgpminer": types.SimpleNamespace()})["sha256"],
                         self.sha(self.user_file))

    def test_file_outside_the_selected_folder(self):
        self.refused(K.OUTSIDE, path=self.user_file)                                 # bundled chosen, user file loaded
        self.refused(K.OUTSIDE, path=self.bundled_file, env={K.VARIABLE: self.user})
        loose = self.write(os.path.join(self.user, "engine_standin.bin"), b"beside the package")
        self.refused(K.OUTSIDE, path=loose, env={K.VARIABLE: self.user})

    def test_a_second_distinct_module_for_the_same_file(self):
        self.refused(K.SEVERAL, path=self.user_file, env={K.VARIABLE: self.user}, extra={"_sgpminer": module(self.user_file)})

    def test_a_package_link_that_leads_outside_the_selected_folder(self):
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "sgpminer"))
        target = self.write(os.path.join(elsewhere, "sgpminer", "engine_standin.bin"), b"elsewhere stand-in")
        chosen = os.path.join(self.tmp, "chosen")
        os.makedirs(chosen)
        os.symlink(os.path.join(elsewhere, "sgpminer"), os.path.join(chosen, "sgpminer"))
        self.refused(K.OUTSIDE, path=os.path.join(chosen, "sgpminer", "engine_standin.bin"), env={K.VARIABLE: chosen})
        self.refused(K.OUTSIDE, path=target, env={K.VARIABLE: chosen})

    def test_a_link_inside_the_folder_that_leads_outside(self):
        outside = self.write(os.path.join(self.tmp, "outside.bin"), b"outside")
        link = os.path.join(self.user, "sgpminer", "linked.bin")
        os.symlink(outside, link)
        self.refused(K.OUTSIDE, path=link, env={K.VARIABLE: self.user})

    def test_bundled_engine_without_a_good_expected_digest(self):
        self.refused(K.BUNDLED_MISMATCH, path=self.bundled_file)                     # no digest file yet
        for text in ("not a digest", "", self.sha(self.bundled_file).upper(), "0" * 64):
            with self.subTest(text=text[:8]):
                self.write(os.path.join(self.root, "engine", "BUNDLED_ENGINE.sha256"), text.encode())
                self.refused(K.BUNDLED_MISMATCH, path=self.bundled_file)

    def test_the_variable_naming_the_bundled_folder_is_still_the_bundled_engine(self):
        self.refused(K.BUNDLED_MISMATCH, path=self.bundled_file, env={K.VARIABLE: os.path.dirname(self.bundled)})

    def test_a_files_own_hash_never_authorises_it(self):
        self.write(os.path.join(self.bundled, "BUNDLED_ENGINE.sha256"), self.sha(self.bundled_file).encode())
        self.refused(K.BUNDLED_MISMATCH, path=self.bundled_file)


class VariableEntry(Base):
    """E1 with SGP_MINER_ENGINE_DIR (E-rc25-15, T-RD31 of E-rc25-31), on stand-in bytes: nothing is loaded. The entry
    chosen is the first `sgpminer/_sgpminer<suffix>` present; a link there (to a file, or leading nowhere) is refused."""
    def entry(self, k=0):
        return os.path.join(self.user, "sgpminer", "_sgpminer" + importlib.machinery.EXTENSION_SUFFIXES[k])

    def before(self):
        return K._engine_file(self.root, {K.VARIABLE: self.user})[1]

    def test_the_first_regular_entry_is_hashed(self):
        with self.assertRaises(K._EngineLoadError):
            self.before()                                                       # no entry: refused
        self.write(os.path.join(self.user, "sgpminer", "_sgpminer.py"), b"raise SystemExit(1)\n")
        with self.assertRaises(K._EngineLoadError):
            self.before()                                                       # a pure-Python module is never chosen
        self.write(self.entry(1), b"a later suffix")
        self.assertEqual(self.before(), self.sha(self.entry(1)))
        self.write(self.entry(0), b"the first suffix")
        self.assertEqual(self.before(), self.sha(self.entry(0)))                # the control for the link cases

    def test_a_link_at_the_entry_is_refused(self):
        self.write(self.entry(1), b"a later suffix")
        for target in (self.user_file, os.path.join(self.tmp, "nowhere")):     # to a file; leading nowhere
            with self.subTest(target=os.path.basename(target)):
                os.symlink(target, self.entry(0))
                with self.assertRaises(K._EngineLoadError):
                    self.before()
                os.unlink(self.entry(0))


    def test_the_bundled_folder_named_by_the_variable_needs_the_bundled_digest(self):
        path = self.write(os.path.join(self.bundled, "_sgpminer" + importlib.machinery.EXTENSION_SUFFIXES[0]), b"stand-in")
        env = {K.VARIABLE: os.path.dirname(self.bundled)}
        with self.assertRaises(K._EngineFileError):
            K._engine_file(self.root, env)[1]                             # no digest file
        self.expect(self.sha(path))
        self.assertEqual(K._engine_file(self.root, env)[1], self.sha(path))


class Wording(unittest.TestCase):
    def test_fixed_messages_show_no_path(self):
        for message in FIXED + (K.CHANGED,):
            self.assertNotIn(os.sep, message)

    def test_folder_choice_label_has_no_path(self):
        folder, label = K._select_engine_dir("/x", {K.VARIABLE: "/some/where"})
        self.assertEqual((folder, label), ("/some/where", K.VARIABLE))
        self.assertEqual(K._select_engine_dir("/x", {K.VARIABLE: ""}), (os.path.join("/x", "engine", "prebuilt"), K.BUNDLED_LABEL))
        self.assertNotIn(os.sep, K.BUNDLED_LABEL)

    def test_no_text_presents_the_check_as_proof(self):
        for rel in ("lib/engine_file_check.py", "lib/cli.py", "bin/sgp-miner", "tests/run_tests.py"):
            with self.subTest(file=rel):
                text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
                self.assertIsNone(CLAIM.search(text), CLAIM.search(text) and CLAIM.search(text).group(0))
        entry = K._record_entry({"sha256": "a" * 64, "authorised_match": K.NOT_MATCHED}, K.VARIABLE, "1.0")
        self.assertIsNone(CLAIM.search(json.dumps(entry)))

    def test_the_limit_is_stated(self):
        self.assertIn("replaced after loading can't be ruled out", K.LIMIT)
        self.assertIn("does not show which exact bytes ran", K.LIMIT)
        self.assertIn("can't be ruled out", " ".join(open(os.path.join(ROOT, "bin", "sgp-miner"), encoding="utf-8").read().split()))

    def test_launcher_uses_the_shared_choice_and_records_no_path(self):
        text = open(os.path.join(ROOT, "bin", "sgp-miner"), encoding="utf-8").read()
        self.assertIn("engine_dir, located = engine_file_check._select_engine_dir(ROOT)", text)
        self.assertNotIn('located = f"', text)
        self.assertIn('cli.main(entry_name="sgp-miner", engine_located_by=located)', text)


class Record(unittest.TestCase):
    def test_version_7_fields(self):
        checked = {"sha256": "b" * 64, "authorised_match": K.MATCHED}
        entry = K._record_entry(checked, K.BUNDLED_LABEL, "2.0")
        self.assertEqual(entry, {"module_dir": None, "extension_file": None, "located_by": K.BUNDLED_LABEL,
                                 "engine_version": "2.0", "extension_sha256": "b" * 64, "authorised_match": K.MATCHED})
        self.assertEqual(checked, {"sha256": "b" * 64, "authorised_match": K.MATCHED})
        self.assertEqual(cli.RUN_RECORD_VERSION, "sgp-miner-run-record-7")

    def test_one_check_before_mining_only(self):
        self.assertEqual(open(os.path.join(ROOT, "lib", "cli.py"), encoding="utf-8").read().count("_check_loaded_engine("), 1)


class Runner(Base):
    def test_start_refused_runs_no_tests(self):
        code, message, first = K._runner_start(self.root, {}, {K.VARIABLE: self.user})
        self.assertEqual((code, message, first), (2, "ENGINE ERROR\n  %s\n\nNo tests were run." % K.UNIDENTIFIED, None))

    def test_start_and_end_with_the_same_file(self):
        mods, env = {K.MODULE: module(self.user_file)}, {K.VARIABLE: self.user}
        code, message, first = K._runner_start(self.root, mods, env)
        self.assertEqual((code, message), (0, None))
        self.assertEqual(K._runner_end(self.root, first, mods, env), (0, None))

    def test_end_with_a_changed_file_or_a_failed_check(self):
        mods, env = {K.MODULE: module(self.user_file)}, {K.VARIABLE: self.user}
        first = K._runner_start(self.root, mods, env)[2]
        self.write(self.user_file, b"changed during the tests")
        self.assertEqual(K._runner_end(self.root, first, mods, env), (1, "ENGINE ERROR\n  %s\n\nThe test result is not valid." % K.CHANGED))
        os.remove(self.user_file)
        self.assertEqual(K._runner_end(self.root, first, mods, env), (1, "ENGINE ERROR\n  %s\n\nThe test result is not valid." % K.UNIDENTIFIED))
        self.assertEqual(K._runner_end(self.root, None, {}, env)[0], 1)

    def test_runner_script_uses_both_checks(self):
        text = open(os.path.join(HERE, "run_tests.py"), encoding="utf-8").read()
        start, find, end = (text.index(x) for x in ("_runner_start(ROOT)", "loadTestsFromNames(", "_runner_end(ROOT, first)"))
        self.assertLess(start, find)
        self.assertLess(find, end)
        self.assertNotIn("__file__)}", text.split("import sgpminer")[1])


class Command(Base):
    def setUp(self):
        super().setUp()
        self.input = self.write(os.path.join(self.tmp, "graphs.json"),
                                json.dumps([{"id": "g%d" % i, "vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}
                                            for i in range(2)]).encode())
        self.out = os.path.join(self.tmp, "out")
        self.mined = 0
        self.calls = 0

    def run_command(self, *extra, mod="user", env=None, stop=False, root=None):
        def mine(graphs, **config):
            self.mined += 1
            if stop:
                raise RuntimeError("stand-in stop")
            return {"patterns": [{"support": 2, "delta": 2, "extent": [0, 1]}], "arcs": [], "graph_patterns": [],
                    "record": {"final_threshold": 1, "label_scheme_token": "raw"}}

        def streaming(result, graphs, path, label_scheme=None, **config):
            with open(path, "xb") as fh:
                fh.write(b"streaming")
            return hashlib.sha256(b"streaming").hexdigest()

        real_check = K._check_loaded_engine

        def counted(*a, **k):
            self.calls += 1
            return real_check(*a, **k)

        engine = types.SimpleNamespace(
            mine=mine, enumerate_frequent=lambda *a, **k: {"patterns": []}, save_result=None, RAW_LABEL_SCHEME="raw",
            ENGINE_VERSION="stand-in", _DEFAULTS={"include_single_vertex": True, "support_universe": "scientific",
                                                   "tie_rule": "fail"},
            **{k: v for k, v in __import__("test_command_checks").engine_package_functions().items()
               if k in ("_r", "_spelling", "_Route", "_publish")})   # RULES' spelling tables (Pass C), the one check
        # (Pass D) and the publication mechanism the command's JSON files go through (E-rc25-44)
        loaded = {"user": {K.MODULE: module(self.user_file)}, "bundled": {K.MODULE: module(self.bundled_file)},
                  "none": {}}[mod]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(sys.modules, {"sgpminer": engine, **loaded}), \
                mock.patch.dict(os.environ, env if env is not None else {K.VARIABLE: self.user}), \
                mock.patch.object(cli, "PACKAGE_ROOT", root or self.root), \
                mock.patch.object(K, "_check_loaded_engine", counted), \
                mock.patch.object(streaming_interchange, "save_result_streaming", streaming), \
                mock.patch.object(cli, "engine_graphs", return_value=[]), \
                mock.patch.object(cli, "effective_regime", return_value={"derived": False, "reason": "stand-in"}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            # Isolation: an engine module that this test did not choose (for example the real engine, which
            # tests/run_tests.py loads before any test) is taken out for the call; patch.dict puts it back afterwards.
            for name in [n for n in sys.modules if n not in loaded and n.rsplit(".", 1)[-1] == "_sgpminer"]:
                del sys.modules[name]
            code = cli.main(["--input", self.input, "--min-support", "1", "--delta", "1", "--output", self.out, *extra],
                            entry_name="sgp-miner", engine_located_by=K.VARIABLE)
        return code, out.getvalue(), err.getvalue()

    def assert_refused(self, result, message):
        code, _, err = result
        self.assertEqual((code, err, self.mined), (2, "\nENGINE ERROR\n  %s\n\nNothing was mined.\n" % message, 0))
        self.assertFalse(os.path.lexists(self.out))

    def test_refused_before_the_output_folder_and_mining(self):
        self.assert_refused(self.run_command(mod="none"), K.UNIDENTIFIED)

    def test_bundled_engine_refused_until_its_digest_exists(self):
        self.assert_refused(self.run_command(mod="bundled", env={K.VARIABLE: ""}), K.BUNDLED_MISMATCH)
        self.assert_refused(self.run_command(mod="user", env={K.VARIABLE: ""}), K.OUTSIDE)

    def test_existing_checks_and_validate_only_come_first(self):
        code, out, err = self.run_command("--validate-only", mod="none")
        self.assertEqual((code, self.calls, self.mined), (0, 0, 0))
        code, _, err = self.run_command("--object-id-scheme", "bad scheme!", mod="none")
        self.assertEqual((code, self.calls), (2, 0))
        self.assertIn("OBJECT ID SCHEME ERROR", err)
        self.assertNotIn("ENGINE ERROR", err)

    def test_accepted_run_records_version_7(self):
        code, _, err = self.run_command()
        self.assertEqual((code, err, self.mined, self.calls), (0, "", 1, 1))
        record = json.load(open(os.path.join(self.out, "run_record.json")))
        self.assertEqual(record["run_record_version"], "sgp-miner-run-record-7")
        self.assertEqual(record["engine_artifact"], {
            "module_dir": None, "extension_file": None, "located_by": K.VARIABLE, "engine_version": "stand-in",
            "extension_sha256": self.sha(self.user_file), "authorised_match": K.NOT_MATCHED})
        self.assertNotIn(self.tmp, json.dumps(record["engine_artifact"]))

    def test_a_failed_run_keeps_the_check_from_before_mining(self):
        code, _, err = self.run_command(stop=True)
        self.assertEqual((code, self.calls), (1, 1))
        record = json.load(open(os.path.join(self.out, "run_record.json")))
        self.assertEqual(record["engine_artifact"]["extension_sha256"], self.sha(self.user_file))

    def test_a_file_changed_after_the_check_is_not_seen(self):
        """One check only: the record keeps the digest from before mining; it is not checked again."""
        before = self.sha(self.user_file)
        def after_the_check(path):
            self.write(self.user_file, b"replaced after the check")
            os.mkdir(path, 0o700)
            made = os.lstat(path)
            return None, (made.st_dev, made.st_ino)
        with mock.patch.object(cli, "_make_output_folder", side_effect=after_the_check):
            code, _, _ = self.run_command()
        self.assertEqual(code, 0)
        self.assertEqual(json.load(open(os.path.join(self.out, "run_record.json")))["engine_artifact"]["extension_sha256"], before)

    def test_old_records_are_not_changed(self):
        old = self.write(os.path.join(self.tmp, "old_run_record.json"), b'{"run_record_version": "sgp-miner-run-record-6"}\n')
        self.run_command()
        self.assertEqual(open(old, "rb").read(), b'{"run_record_version": "sgp-miner-run-record-6"}\n')


if __name__ == "__main__":
    unittest.main()
