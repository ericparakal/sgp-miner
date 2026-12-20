# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: the command's new output folder, its run record, failed writes, and messages printed after the record is closed.

Mining, the result writers, the settings read-back and the engine details are Python stand-ins, so these tests do not
load the engine. Every change during a run is made by a stand-in at a fixed point. There are no timing races.
"""
import contextlib, hashlib, io, json, os, sys, tempfile, types, unittest
import unittest.mock as mock

import cli
import result_writer
import streaming_interchange

REFUSED = "\nOUTPUT FOLDER ERROR\n  %s\n\nNothing was mined.\n"
EXISTS = "the output name already exists; choose a new name"
NOT_MADE = "the output folder could not be created"
STOPPED = "\nRUN STOPPED: error\n  %s\n"
APPEARED = "an output name appeared during the run; nothing was replaced and no run record was written"
# E-rc25-44: a failed write publishes nothing; the message names the file and says so (was "could not be completely
# written", with the bytes written left under run_record.json)
NO_RECORD = ("the run record could not be written (OSError); nothing was published under run_record.json; do not "
             "use this folder")
NOT_PRINTED = "SUMMARY NOT PRINTED: the run record was not changed\n"
NOTE = "note: mining_result.json.gz was written by the engine"   # E-rc25-26: the note's wording changes; its presence is kept
DEFAULT_FILES = ["arcs.json", "graph_patterns.json", "patterns.json"]
EXPORTS = ("--export-frequent-population", "--export-interchange")
WRITE_ORDER = ["patterns.json", "arcs.json", "graph_patterns.json", "frequent_population.json"]   # the command's order


def setUpModule():
    """The engine-writer route's stand-in package takes the engine package's own pure-Python functions once, from a private
    copy made with tempfile.mkdtemp (test_command_checks.engine_package_functions). Taken here, before any test replaces
    os.mkdir, so that every test of this module also passes when it is run alone."""
    import test_command_checks as HARNESS
    HARNESS.engine_package_functions()


def snapshot(root):
    """Every entry under root, without following links: its type, inode, and contents or link text."""
    found = {}
    for folder, dirs, files in os.walk(root):
        for name in dirs + files:
            path = os.path.join(folder, name)
            info = os.lstat(path)
            data = os.readlink(path) if os.path.islink(path) else None
            if os.path.isfile(path) and data is None:
                with open(path, "rb") as fh:
                    data = fh.read()
            found[os.path.relpath(path, root)] = (info.st_mode, info.st_ino, data)
    return found


class Stream(io.StringIO):
    """A text stream that fails on chosen text, or when flushed after that text. It has no file descriptor."""
    def __init__(self, fail_on=None, fail_flush_after=None, error=OSError):
        super().__init__()
        self.fail_on, self.fail_flush_after, self.error = fail_on, fail_flush_after, error

    def write(self, text):
        if self.fail_on is not None and self.fail_on in text:
            raise self.error("stand-in")
        return super().write(text)

    def flush(self):
        if self.fail_flush_after is not None and self.fail_flush_after in self.getvalue():
            raise self.error("stand-in")


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.input = os.path.join(self.root, "graphs.json")
        with open(self.input, "w", encoding="utf-8") as fh:
            json.dump([{"id": "é%d" % i, "vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]} for i in range(2)], fh)
        self.out = os.path.join(self.root, "out")
        self.mined = 0

    def run_command(self, *extra, during=None, stop=False, output=None, out=None, err=None, enumerate_error=None):
        """(exit code, stdout, stderr). `during` runs in place of mining."""
        def mine(graphs, **config):
            self.mined += 1
            if during:
                during()
            if stop:
                raise RuntimeError("stand-in stop")
            return {"patterns": [{"support": 2, "delta": 2, "extent": [0, 1]}], "arcs": [], "graph_patterns": [],
                    "record": {"final_threshold": 1, "label_scheme_token": "raw"}}

        def enumerate_frequent(graphs, *rest, **config):
            if enumerate_error:
                raise enumerate_error
            return {"patterns": []}

        def native(result, graphs, path, **config):
            with open(path, "wb") as fh:                # Pass N: as the engine's WriteFile (std::ofstream, truncate)
                fh.write(b"native")

        def streaming_at(req, exclusive, report_bytes, dir_fd):
            path = req.path                             # the request holds the path (step 0)
            if dir_fd is None:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
            else:                                       # the command's route: inside the held output folder
                fd = os.open(os.path.basename(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666, dir_fd=dir_fd)
            with open(fd, "wb") as fh:
                fh.write(b"streaming")
            if report_bytes is not None:
                report_bytes(len(b"streaming"))
            return hashlib.sha256(b"streaming").hexdigest()

        import test_command_checks as HARNESS         # the shared stand-in engine package of the engine-writer route
        engine = HARNESS.engine_route_stand_in(
            native, mine=mine, enumerate_frequent=enumerate_frequent, RAW_LABEL_SCHEME="raw",
            _DEFAULTS={"include_single_vertex": True, "support_universe": "scientific", "tie_rule": "fail"})
        out, err = out or Stream(), err or Stream()
        with mock.patch.dict(sys.modules, {"sgpminer": engine}), \
                mock.patch.object(streaming_interchange, "_streaming_request", lambda *a, path=None, **k: types.SimpleNamespace(tag="request", path=path)), \
                mock.patch.object(streaming_interchange, "_save_streaming", streaming_at), \
                mock.patch.object(cli, "engine_graphs", return_value=[]), \
                mock.patch.object(cli, "effective_regime", return_value={"derived": False, "reason": "stand-in"}), \
                mock.patch.object(cli, "_engine_artifact", return_value={}), \
                mock.patch.object(cli.engine_file_check, "_check_loaded_engine", return_value={}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--input", self.input, "--min-support", "1", "--delta", "1",
                             "--output", self.out if output is None else output, *extra])
        return code, out.getvalue(), err.getvalue()

    def refused(self, output, message):
        before = snapshot(self.root)
        code, _, err = self.run_command(output=output)
        self.assertEqual((code, err, self.mined), (2, REFUSED % message, 0))
        self.assertEqual(snapshot(self.root), before)

    def record(self):
        with open(os.path.join(self.out, "run_record.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def completed(self, names):
        """The record entries of files completely written: each file's SHA-256 and size, from the bytes on disk."""
        out = {}
        for name in names:
            with open(os.path.join(self.out, name), "rb") as fh:
                data = fh.read()
            out[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        return out

    def add(self, name):
        """Another program's file, added to the output folder during the run."""
        with open(os.path.join(self.out, name), "x", encoding="utf-8") as fh:
            fh.write("OTHER")

    def failing_write(self, name, error, after=0):
        """The file called `name` accepts `after` bytes and then fails."""
        real = cli._HashedFile.write

        def write(hashed, data):
            if hashed.name == name:
                if hashed.bytes >= after:
                    raise error
                data = memoryview(data)[:after]
            return real(hashed, data)
        return mock.patch.object(cli._HashedFile, "write", write)


class NewFolder(Base):
    def test_every_existing_name_is_refused(self):
        other, full = os.path.join(self.root, "other.txt"), os.path.join(self.root, "full")
        os.mkdir(full)
        for path in (other, os.path.join(full, "patterns.json")):
            with open(path, "x", encoding="utf-8") as fh:
                fh.write("OTHER")
        names = {"file": other, "full folder": full, "the input": self.input}
        for name, make in (("empty folder", os.mkdir), ("link to a file", lambda p: os.symlink(other, p)),
                           ("link to a folder", lambda p: os.symlink(full, p)), ("link to the input", lambda p: os.symlink(self.input, p)),
                           ("broken link", lambda p: os.symlink(os.path.join(self.root, "missing"), p))):
            names[name] = os.path.join(self.root, name.replace(" ", "_"))
            make(names[name])
        for name, path in names.items():
            for end in ("", os.sep, os.sep + "." + os.sep):
                with self.subTest(name=name, end=end):
                    self.refused(path + end, EXISTS)

    def test_dot_names_are_refused_and_make_no_parent(self):
        for output in (".", "..", "./", "./.", "../", os.path.join(self.root, "new", ".."),
                       os.path.join(self.root, "new", "..") + os.sep, os.path.join(self.root, "new", "..", ".")):
            with self.subTest(output=os.path.relpath(output, self.root)):
                self.refused(output, EXISTS)

    def test_the_root_folder_is_refused(self):
        for output in (os.sep, os.sep * 2, os.sep + "."):      # mkdir, makedirs and stat are stand-ins: the real root
            calls = []                                         # folder is never touched, not even looked at

            def makedirs(path, *a, **k):
                calls.append(("makedirs", path))
                if path != os.sep:
                    raise AssertionError("makedirs on a path other than the root folder: %r" % (path,))

            def fake_stat(path, *a, **k):
                calls.append(("stat", path))
                if path != os.sep or a or k:
                    raise AssertionError("stat on a path other than the root folder: %r" % (path,))
                return os.stat_result((0o40755, 2, 1, 1, 0, 0, 0, 0, 0, 0))
            before = snapshot(self.root)                       # taken outside the stand-ins
            with self.subTest(output=output):
                guarded = types.SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if not k.startswith("__")})
                guarded.mkdir, guarded.makedirs, guarded.stat = mock.Mock(side_effect=FileExistsError), makedirs, fake_stat
                mkdir = guarded.mkdir                          # the command's own os calls only (cli.os)
                with mock.patch.object(cli, "os", guarded):
                    code, _, err = self.run_command(output=output)
                self.assertEqual((code, err, self.mined), (2, REFUSED % EXISTS, 0))
                self.assertEqual(snapshot(self.root), before)
                self.assertEqual(mkdir.call_args, mock.call(os.sep, 0o700))
            self.assertTrue(calls and all(path == os.sep for _, path in calls), calls)

    def test_names_that_cannot_be_made(self):
        broken = os.path.join(self.root, "broken")
        os.symlink(os.path.join(self.root, "missing"), broken)
        for output in ("", os.path.join(self.input, "out"), os.path.join(self.input, "a", "out"),
                       os.path.join(broken, "out"), os.path.join(self.root, "null\0name")):
            with self.subTest(output=output[-12:]):
                self.refused(output, NOT_MADE)

    def test_another_mkdir_error(self):
        with mock.patch.object(cli.os, "mkdir", side_effect=PermissionError("stand-in")):
            self.refused(self.out, NOT_MADE)

    def test_endings_and_parents(self):
        os.mkdir(os.path.join(self.root, "real"))
        os.symlink(os.path.join(self.root, "real"), os.path.join(self.root, "link"))
        for number, (output, made) in enumerate((("plain", "plain"), ("slash//", "slash"), ("dot/.", "dot"), ("dots/././/", "dots"),
                                                 ("a/b/c", "a/b/c"), ("link/new", "real/new"))):
            with self.subTest(output=output):
                path = os.path.join(self.root, made)
                seen = []
                code, _, err = self.run_command(output=os.path.join(self.root, output),
                                                during=lambda: seen.append((os.path.isdir(path), os.listdir(path))))
                self.assertEqual((code, err, seen, self.mined), (0, "", [(True, [])], number + 1))
                self.assertEqual(sorted(os.listdir(path)), DEFAULT_FILES + ["run_record.json"])

    def test_a_folder_made_just_before_mkdir_is_refused(self):
        real = os.mkdir

        def mkdir(path, *rest, **options):
            real(path)
            with open(os.path.join(path, "theirs.txt"), "x") as fh:
                fh.write("OTHER")
            return real(path, *rest, **options)
        with mock.patch.object(cli.os, "mkdir", mkdir):
            code, _, err = self.run_command()
        self.assertEqual((code, err, self.mined), (2, REFUSED % EXISTS, 0))
        self.assertEqual(os.listdir(self.out), ["theirs.txt"])

    def test_two_runs_with_the_same_name(self):
        second = []

        def during():
            if self.mined == 1:
                second.append(self.run_command()[::2])
        self.assertEqual(self.run_command(during=during)[0], 0)
        self.assertEqual((second, self.mined), ([(2, REFUSED % EXISTS)], 1))
        before = snapshot(self.out)
        self.assertEqual(self.run_command()[::2], (2, REFUSED % EXISTS))
        self.assertEqual((snapshot(self.out), self.mined), (before, 1))

    def test_earlier_refusals_and_validate_only_make_nothing(self):
        output = os.path.join(self.root, "parent", "out")
        for extra, code in ((("--validate-only",), 0), (("--object-universe", "9"), 2), (("--object-id-scheme", "!"), 2)):
            with self.subTest(extra=extra):
                before = snapshot(self.root)
                self.assertEqual((self.run_command(*extra, output=output)[0], self.mined), (code, 0))
                self.assertEqual(snapshot(self.root), before)


class Record(Base):
    def check_entries(self, names):
        outputs = self.record()["outputs"]
        self.assertEqual(sorted(outputs), sorted(names))
        for name in names:
            if name.endswith(".json"):
                with open(os.path.join(self.out, name), "rb") as fh:
                    data = fh.read()
                self.assertEqual(outputs[name], {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
                json.loads(data)
                self.assertTrue(data.endswith(b"\n"))
        return outputs

    def test_default_files(self):
        code, out, err = self.run_command()
        self.assertEqual((code, err, self.record()["status"]), (0, "", "completed"))
        self.check_entries(DEFAULT_FILES)
        self.assertNotIn(NOTE, out)
        order = [out.index(text) for text in ("result   :", "regime   :", "cost     :", "written  :", "patterns.json", "total    :")]
        self.assertEqual(order, sorted(order))

    def test_exports(self):
        digest = hashlib.sha256(b"streaming").hexdigest()
        for writer, entry in (("streaming", {"sha256": digest, "bytes": len(b"streaming")}),
                              ("engine", {"sha256": None, "bytes": None})):
            with self.subTest(writer=writer), mock.patch.object(result_writer, "SELECTED", writer):
                self.out = os.path.join(self.root, writer)
                code, out, err = self.run_command(*EXPORTS)
                self.assertEqual((code, err), (0, ""))
                outputs = self.check_entries(DEFAULT_FILES + ["frequent_population.json", "mining_result.json.gz"])
                self.assertEqual(outputs["mining_result.json.gz"], entry)
                self.assertEqual(out.count(NOTE), int(writer == "engine"))

    def test_the_bytes_are_the_ones_written_even_if_the_file_then_changes(self):
        real = cli.write_v3_outputs
        written = []

        def change(*rest):
            path = os.path.join(self.out, "patterns.json")
            with open(path, "rb") as fh:
                written.append(fh.read())
            with open(path, "wb") as fh:
                fh.write(b"CHANGED")
            return real(*rest)
        with mock.patch.object(cli, "write_v3_outputs", change):
            self.assertEqual(self.run_command()[0], 0)
        self.assertEqual(self.record()["outputs"]["patterns.json"],
                         {"sha256": hashlib.sha256(written[0]).hexdigest(), "bytes": len(written[0])})

    def test_partial_writes_are_counted_once(self):
        real = cli.io.FileIO

        class Short(real):
            def write(self, data):
                return super().write(memoryview(data)[:7])
        with mock.patch.object(cli.io, "FileIO", Short):
            self.assertEqual(self.run_command()[0], 0)
        self.check_entries(DEFAULT_FILES)

    def test_a_file_this_run_did_not_write_is_not_listed(self):
        self.assertEqual(self.run_command(during=lambda: self.add("frequent_population.json"))[0], 0)
        self.check_entries(DEFAULT_FILES)
        self.out = os.path.join(self.root, "stopped")
        self.assertEqual(self.run_command(during=lambda: self.add("patterns.json"), stop=True)[0], 1)
        self.assertEqual((self.record()["status"], self.record()["outputs"]), ("error", {}))

    def test_result_writer_returns_only_the_name(self):
        import test_command_checks as HARNESS
        engine = HARNESS.engine_route_stand_in(lambda *rest, **config: None, RAW_LABEL_SCHEME="raw")
        with mock.patch.object(streaming_interchange, "_streaming_request", return_value="request"), \
                mock.patch.object(streaming_interchange, "_save_streaming", return_value="digest"):
            for writer in ("streaming", "engine"):
                with mock.patch.object(result_writer, "SELECTED", writer):
                    self.assertEqual(result_writer._save_result(engine, {}, [], "x"), writer)


class Failures(Base):
    def test_a_stopped_run(self):
        code, out, err = self.run_command(stop=True)
        self.assertEqual((code, err), (1, STOPPED % "RuntimeError: stand-in stop"))
        self.assertEqual((os.listdir(self.out), self.record()["status"], self.record()["outputs"]),
                         (["run_record.json"], "error", {}))
        self.assertNotIn("result   :", out)

    def test_a_name_that_appears_is_not_replaced_and_no_record_is_written(self):
        for name in DEFAULT_FILES + ["frequent_population.json", "run_record.json"]:
            for stop in (False, True):
                if stop and name != "run_record.json":
                    continue
                with self.subTest(name=name, stop=stop):
                    self.out = os.path.join(self.root, "%s_%s" % (name, stop))
                    code, out, err = self.run_command("--export-frequent-population", stop=stop, during=lambda: self.add(name))
                    self.assertEqual((code, err), (1, STOPPED % APPEARED))
                    with open(os.path.join(self.out, name), encoding="utf-8") as fh:
                        self.assertEqual(fh.read(), "OTHER")
                    self.assertEqual(os.path.lexists(os.path.join(self.out, "run_record.json")), name == "run_record.json")
                    self.assertNotIn("written  :", out)
                    self.assertNotIn("result   :", out)

    def test_a_link_to_the_input_that_appears_is_not_followed(self):
        with open(self.input, "rb") as fh:
            before = fh.read()
        for name in DEFAULT_FILES + ["run_record.json"]:
            for make in (os.symlink, os.link):
                with self.subTest(name=name, make=make.__name__):
                    self.out = os.path.join(self.root, name + make.__name__)
                    code, _, err = self.run_command(during=lambda: make(self.input, os.path.join(self.out, name)))
                    self.assertEqual((code, err), (1, STOPPED % APPEARED))
                    with open(self.input, "rb") as fh:
                        self.assertEqual(fh.read(), before)

    def test_a_failed_output_file_gives_an_error_record(self):
        for name in DEFAULT_FILES + ["frequent_population.json"]:
            for after in (0, 5):
                with self.subTest(name=name, after=after), self.failing_write(name, OSError("stand-in"), after):
                    self.out = os.path.join(self.root, "%s_%d" % (name, after))
                    code, out, err = self.run_command("--export-frequent-population")
                    reason = "the output files could not be completed (OSError); nothing was published under " + name
                    self.assertEqual((code, err), (1, STOPPED % reason))
                    record = self.record()
                    self.assertEqual((record["status"], record["failure_reason"]), ("error", reason))
                    done = WRITE_ORDER[:WRITE_ORDER.index(name)]
                    self.assertEqual(record["outputs"], self.completed(done))
                    # E-rc25-44: nothing at the failed file's name (was: its `after` bytes), and no staging entry left
                    self.assertFalse(os.path.lexists(os.path.join(self.out, name)))
                    self.assertEqual(sorted(os.listdir(self.out)), sorted(done + ["run_record.json"]))
                    self.assertNotIn("result   :", out)

    def test_a_failed_export_gives_an_error_record(self):
        code, _, err = self.run_command(*EXPORTS, enumerate_error=ValueError("stand-in"))
        reason = "the output files could not be completed (ValueError)"
        self.assertEqual((code, err, self.record()["failure_reason"]), (1, STOPPED % reason, reason))
        self.assertEqual(self.record()["outputs"], self.completed(DEFAULT_FILES))
        self.assertEqual(sorted(os.listdir(self.out)), DEFAULT_FILES + ["run_record.json"])

    def test_a_failed_record(self):
        for stop in (False, True):
            for after in (0, 5):
                with self.subTest(stop=stop, after=after), self.failing_write("run_record.json", OSError("stand-in"), after):
                    self.out = os.path.join(self.root, "%s_%d" % (stop, after))
                    code, out, err = self.run_command(stop=stop)
                    self.assertEqual((code, err), (1, STOPPED % NO_RECORD))
                    # E-rc25-44: nothing at run_record.json (was: its `after` bytes), and no staging entry left
                    self.assertFalse(os.path.lexists(os.path.join(self.out, "run_record.json")))
                    self.assertEqual(sorted(os.listdir(self.out)), [] if stop else DEFAULT_FILES)
                    self.assertNotIn("written  :", out)
                    self.assertNotIn("result   :", out)


class Printing(Base):
    def test_summary_errors_never_change_the_record(self):
        for number, options in enumerate((dict(fail_on="result   :"), dict(fail_on="written  :"), dict(fail_on="total    :"),
                                          dict(fail_flush_after="total    :"), dict(fail_on="cost     :", error=ValueError))):
            with self.subTest(**{k: str(v) for k, v in options.items()}):
                self.out = os.path.join(self.root, "out%d" % number)
                code, _, err = self.run_command(out=Stream(**options))
                self.assertEqual((code, err), (1, NOT_PRINTED))
                self.assertEqual((self.record()["status"], sorted(self.record()["outputs"])), ("completed", DEFAULT_FILES))

    def test_a_stop_message_error_never_changes_the_record(self):
        for number, options in enumerate((dict(fail_on="RUN STOPPED"), dict(fail_flush_after="RUN STOPPED"))):
            with self.subTest(**options):
                self.out = os.path.join(self.root, "out%d" % number)
                self.assertEqual(self.run_command(stop=True, err=Stream(**options))[0], 1)
                self.assertEqual((self.record()["status"], self.record()["outputs"]), ("error", {}))

    def test_both_streams_fail(self):
        code, _, err = self.run_command(out=Stream(fail_on="result   :"), err=Stream(fail_on="SUMMARY"))
        self.assertEqual((code, err, self.record()["status"]), (1, "", "completed"))

    def test_the_record_is_closed_before_anything_is_printed_about_the_run(self):
        test = self

        class Check(Stream):
            checked = 0

            def write(self, text):
                if any(word in text for word in ("result   :", "RUN STOPPED")):
                    Check.checked += 1
                    test.record()
                return super().write(text)
        self.assertEqual(self.run_command(out=Check())[0], 0)
        self.out = os.path.join(self.root, "stopped")
        self.assertEqual(self.run_command(stop=True, err=Check())[0], 1)
        self.assertEqual(Check.checked, 2)


if __name__ == "__main__":
    unittest.main()
