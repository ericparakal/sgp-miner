# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass T: the command's own JSON files through the one publication mechanism (registered difference E-rc25-44), and the
arc rule's grouped form (same verdicts as the rule on each arc in order). Stand-in engine only.

- T-RD44: a failed write, a stored file that does not verify, or a failed synchronisation of the staged file publishes
  NOTHING under the file's name and leaves no staging entry (unnamed staging, and the named fallback); an existing name
  is never replaced (exclusive), also not a link to another file; the published file is the verified staged file with
  the mode an ordinary new file gets; the run record's "completed" status is separate from a file's publication: a
  record published whose folder cannot be synchronised stops the run (exit 1, RUN STOPPED) although its own status
  says completed, and a file published before a later failure is listed while the run is an error; the command has
  one writing path (every JSON file goes through the publication mechanism; nothing is created by its final name).
- Truthful report: a failure that leaves an entry at the file's name (e.g. after the link) never says "nothing was
  published under NAME"; it names the entry found and says the publication by this run is not confirmed.
- Arc rule: strict_covers refuses the first failing arc of the given order with that arc's message, on both of its
  paths (few arcs one by one; many arcs grouped by the general pattern), and accepts what the per-arc rule accepts."""
import errno, hashlib, os, stat, struct, sys, unittest
import unittest.mock as mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import cli  # noqa: E402
import test_new_output_folder as _out  # noqa: E402
import test_command_checks as HARNESS  # noqa: E402

FILES = ["patterns.json", "arcs.json", "graph_patterns.json", "frequent_population.json", "run_record.json"]
NOT_VERIFIED = "the stored file did not verify"


def setUpModule():
    _out.setUpModule()


def pub():
    """The publication module the command uses in these tests (the engine package's own, from the stand-in harness)."""
    return HARNESS.engine_package_functions()["_publish"]


def reason(name, kind):
    if name == "run_record.json":
        return ("the run record could not be written (%s); nothing was published under run_record.json; do not use "
                "this folder" % kind)
    return "the output files could not be completed (%s); nothing was published under %s" % (kind, name)


class Base(_out.Base):
    def files_before(self, name):
        return FILES[:FILES.index(name)] if name != "run_record.json" else FILES[:-1]

    def check_failed(self, name, kind, code, err):
        self.assertEqual((code, err), (1, _out.STOPPED % reason(name, kind)))
        self.assertFalse(os.path.lexists(os.path.join(self.out, name)), "something was published under " + name)
        listed = sorted(os.listdir(self.out))
        if name == "run_record.json":
            self.assertEqual(listed, sorted(self.files_before(name)), "a staging entry or another file was left")
        else:
            self.assertEqual(listed, sorted(self.files_before(name) + ["run_record.json"]))
            record = self.record()
            self.assertEqual((record["status"], record["failure_reason"]), ("error", reason(name, kind)))
            self.assertEqual(sorted(record["outputs"]), sorted(self.files_before(name)))


class FailedWriteLeavesNothing(Base):
    def test_a_stored_file_that_does_not_verify_is_not_published(self):
        real = pub().Publication.commit

        def corrupt(p, expected):
            if p.name == target[0]:
                os.pwrite(p.fd, b"#", 0)                 # the stored bytes now differ from the bytes written
            return real(p, expected)
        for name in FILES:
            with self.subTest(name=name), mock.patch.object(pub().Publication, "commit", corrupt):
                target = [name]
                self.out = os.path.join(self.root, "v_" + name)
                code, _, err = self.run_command("--export-frequent-population")
                self.check_failed(name, NOT_VERIFIED, code, err)

    def test_a_failed_sync_of_the_staged_file_publishes_nothing(self):
        real = os.fsync

        def fsync(fd):
            info = os.fstat(fd)
            if stat.S_ISREG(info.st_mode) and info.st_nlink == 0 and written[-1:] == target:
                raise OSError(5, "stand-in")
            return real(fd)
        real_dump = cli._dump

        def dump(path, obj, **k):
            written.append(os.path.basename(path))
            return real_dump(path, obj, **k)
        for name in FILES:
            with self.subTest(name=name):
                target, written = [name], []
                self.out = os.path.join(self.root, "s_" + name)
                with mock.patch.object(os, "fsync", fsync), mock.patch.object(cli, "_dump", dump):
                    code, _, err = self.run_command("--export-frequent-population")
                self.check_failed(name, "OSError", code, err)

    def test_the_named_staging_fallback_leaves_nothing_either(self):
        with mock.patch.object(pub(), "stage_unnamed", lambda dfd, **mode: None):
            for name in FILES:
                for after in (0, 5):
                    with self.subTest(name=name, after=after), self.failing_write(name, OSError("stand-in"), after):
                        self.out = os.path.join(self.root, "n_%s_%d" % (name, after))
                        code, _, err = self.run_command("--export-frequent-population")
                        self.check_failed(name, "OSError", code, err)
            self.out = os.path.join(self.root, "n_ok")
            self.assertEqual(self.run_command("--export-frequent-population")[0], 0)
            self.assertEqual(sorted(os.listdir(self.out)), sorted(FILES))


class EntryFoundAtTheName(Base):
    def test_a_failure_after_the_link_never_says_nothing_was_published(self):
        real = pub().Publication.commit

        def commit(p, expected):
            result = real(p, expected)               # linked under the name (and the folder synchronised)
            if p.name == target[0]:
                raise OSError(5, "stand-in")         # a failure after the link: an entry is at the name
            return result
        for name in FILES:
            with self.subTest(name=name), mock.patch.object(pub().Publication, "commit", commit):
                target = [name]
                self.out = os.path.join(self.root, "f_" + name)
                code, _, err = self.run_command("--export-frequent-population")
                found = os.path.join(self.out, name)
                self.assertTrue(os.path.lexists(found))
                report = ("%s was not confirmed as published by this run; an entry was found at %s; do not use it"
                          % (name, found))
                if name == "run_record.json":
                    expected = "the run record could not be written (OSError); %s; do not use this folder" % report
                else:
                    expected = "the output files could not be completed (OSError); " + report
                    record = self.record()
                    self.assertEqual((record["status"], record["failure_reason"]), ("error", expected))
                    self.assertEqual(sorted(record["outputs"]), sorted(self.files_before(name)))
                self.assertEqual((code, err), (1, _out.STOPPED % expected))
                self.assertNotIn("nothing was published under " + name, err)
                self.assertEqual([e for e in os.listdir(self.out) if ".partial-" in e or e.startswith(".sgp-")], [],
                         "a staging entry was left")


class Exclusive(Base):
    def test_an_existing_name_is_never_replaced(self):
        for name in FILES:
            for make in ("file", "link to a file", "dangling link"):
                with self.subTest(name=name, make=make):
                    self.out = os.path.join(self.root, "x_%s_%s" % (name, make.replace(" ", "_")))
                    other = os.path.join(self.root, "other_" + name)
                    if not os.path.exists(other):
                        with open(other, "w", encoding="utf-8") as fh:
                            fh.write("OTHER")

                    def during(name=name, make=make, other=other):
                        target = os.path.join(self.out, name)
                        if make == "file":
                            with open(target, "x", encoding="utf-8") as fh:
                                fh.write("OTHER")
                        else:
                            os.symlink(other if make == "link to a file" else other + ".missing", target)
                    code, _, err = self.run_command("--export-frequent-population", during=during)
                    self.assertEqual((code, err), (1, _out.STOPPED % _out.APPEARED))
                    target = os.path.join(self.out, name)
                    if make == "file":
                        with open(target, encoding="utf-8") as fh:
                            self.assertEqual(fh.read(), "OTHER")
                    else:
                        self.assertTrue(os.path.islink(target))
                    with open(other, encoding="utf-8") as fh:
                        self.assertEqual(fh.read(), "OTHER", "a link at the name was followed")
                    left = [e for e in os.listdir(self.out) if ".partial-" in e or e.startswith(".sgp-")]
                    self.assertEqual(left, [], "a staging entry was left")

    def test_the_published_file_is_the_verified_staged_file_with_the_usual_mode(self):
        staged = {}
        real = cli._dump

        def dump(path, obj, **k):
            ident = []
            entry = real(path, obj, **dict(k, identity=ident))
            staged[os.path.basename(path)] = (ident[0], entry)
            return entry
        with mock.patch.object(cli, "_dump", dump):
            self.assertEqual(self.run_command("--export-frequent-population")[0], 0)
        umask = os.umask(0o22)
        os.umask(umask)
        for name in FILES:
            info = os.lstat(os.path.join(self.out, name))
            (dev_ino, entry) = staged[name]
            self.assertEqual((info.st_dev, info.st_ino), dev_ino, name + " is not the staged file")
            with open(os.path.join(self.out, name), "rb") as fh:
                data = fh.read()
            self.assertEqual(entry, {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
            self.assertEqual(stat.S_IMODE(info.st_mode), 0o666 & ~umask, name + ": not the mode of a new file")


class CompletedIsNotPublished(Base):
    def unsynced_folder(self, name):
        """os.fsync fails on a folder right after `name` was linked into it (the published file stays)."""
        real = os.fsync

        def fsync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode) and os.path.lexists(os.path.join(self.out, name)) \
                    and not hit:
                hit.append(name)
                raise OSError(5, "Input/output error")
            return real(fd)
        hit = []
        return mock.patch.object(os, "fsync", fsync)

    def test_a_published_record_whose_folder_is_not_synchronised_is_not_a_completed_run(self):
        with self.unsynced_folder("run_record.json"):
            code, out, err = self.run_command()
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("\nRUN STOPPED: error\n  run_record.json: published, durability unconfirmed: "),
                        err)
        self.assertTrue(err.rstrip("\n").endswith("; do not use this folder"), err)
        self.assertEqual(self.record()["status"], "completed")   # the file's own status: written before publication
        self.assertNotIn("written  :", out)

    def test_a_file_published_before_a_failure_is_listed_and_the_run_is_an_error(self):
        with self.unsynced_folder("arcs.json"):
            code, _, err = self.run_command()
        self.assertEqual(code, 1)
        record = self.record()
        self.assertEqual(record["status"], "error")
        self.assertTrue(record["failure_reason"].startswith(
            "the output files could not be completed; arcs.json: published, durability unconfirmed: "))
        self.assertEqual(sorted(record["outputs"]), ["arcs.json", "patterns.json"])
        with open(os.path.join(self.out, "arcs.json"), "rb") as fh:
            data = fh.read()
        self.assertEqual(record["outputs"]["arcs.json"], {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
        self.assertFalse(os.path.lexists(os.path.join(self.out, "graph_patterns.json")))
        self.assertEqual(err, _out.STOPPED % record["failure_reason"])


class OneWritingPath(Base):
    def test_every_json_file_goes_through_the_publication_mechanism(self):
        names, real = [], pub().Publication.__init__

        def init(p, dfd, name, **k):
            names.append((name, k["writer"], k["exclusive"]))
            return real(p, dfd, name, **k)
        opened = []
        real_open = os.open

        def watch(path, flags, *a, **k):
            if isinstance(path, str) and os.path.basename(path) in FILES and flags & (os.O_WRONLY | os.O_RDWR):
                opened.append(path)
            return real_open(path, flags, *a, **k)
        with mock.patch.object(pub().Publication, "__init__", init), mock.patch.object(os, "open", watch):
            self.assertEqual(self.run_command("--export-frequent-population")[0], 0)
        self.assertEqual(sorted(names), sorted((n, pub().STREAMING, True) for n in FILES))
        self.assertEqual(opened, [], "an output file was opened for writing by its name")

    def test_the_command_has_no_direct_file_creation(self):
        with open(cli.__file__, encoding="utf-8") as fh:
            text = fh.read()
        self.assertNotIn('io.FileIO(path, "x"', text)
        self.assertNotIn("def opener(", text)
        self.assertIn("pub_.Publication(", text)


class ArcRuleOrder(unittest.TestCase):
    """The grouped form refuses the first failing arc in the given order with that arc's message."""
    def setUp(self):
        self.R = HARNESS.engine_package_functions()["_r"]

    def outcome(self, extents, deltas, arcs):
        try:
            self.R.strict_covers(extents, deltas, arcs)
            return None
        except self.R.Refusal as e:
            return str(e)

    def test_first_failing_arc_decides_on_both_paths(self):
        cover, delta = self.R.NOT_A_COVER, self.R.DELTA_ABOVE_COVER
        E = [[0, 1, 2, 3], [0, 1], [2, 3], [0], [5, 6]]
        D = [2, 1, 1, 0, 0]
        DH = [3, 1, 1, 0, 0]                          # delta of 0 above |Ext(0)| - |Ext(1)| = 2
        for pad in (0, 64):                           # 64 extra patterns: few arcs, judged one by one
            ext, d, dh = E + [None] * pad, D + [None] * pad, DH + [None] * pad
            with self.subTest(pad=pad):
                self.assertIsNone(self.outcome(ext, d, [(0, 1), (0, 2), (1, 3)]))
                self.assertEqual(self.outcome(ext, dh, [(1, 3), (0, 1), (0, 4)]), delta)
                self.assertEqual(self.outcome(ext, dh, [(1, 3), (0, 4), (0, 1)]), cover)
                self.assertEqual(self.outcome(ext, dh, [(2, 4), (0, 1)]), cover)      # another group's arc first
                self.assertEqual(self.outcome(ext, dh, [(0, 1), (2, 4)]), delta)
                self.assertEqual(self.outcome(ext, d, [(1, 1)]), cover)
                self.assertEqual(self.outcome(ext, d, [(1, 0)]), cover)
                self.assertIsNone(self.outcome(ext, d, [(True, 0), (0, 9 + pad), ("0", 1), (0, 5)] if pad else
                                               [(True, 0), (0, 9), ("0", 1)]))


if __name__ == "__main__":
    unittest.main()


# ---- Pass U (finding 06): what the command reports and the mode its files get ----

class UnknownAfterAFailure(Base):
    """A name that cannot be checked after a failure is reported as unknown, never as "nothing was published"."""

    def test_a_name_that_cannot_be_checked_is_never_reported_as_nothing_published(self):
        real_commit, real_stat, failed = pub().Publication.commit, os.stat, []

        def commit(p, expected):
            result = real_commit(p, expected)
            if p.name == "arcs.json":
                failed.append(1)
                raise OSError(5, "stand-in")
            return result

        def observe(path, *a, **k):
            if failed and path == "arcs.json" and k.get("dir_fd") is not None:
                raise OSError(errno.EIO, "Input/output error")
            return real_stat(path, *a, **k)
        with mock.patch.object(pub().Publication, "commit", commit), mock.patch.object(cli.os, "stat", observe):
            code, _, err = self.run_command("--export-frequent-population")
        found = os.path.join(self.out, "arcs.json")
        expected = ("the output files could not be completed (OSError); %s could not be checked after the failure "
                    "(Input/output error); do not use it" % found)
        self.assertEqual((code, err), (1, _out.STOPPED % expected))
        self.assertEqual(self.record()["failure_reason"], expected)
        self.assertNotIn("nothing was published under arcs.json", err)


class ExportDurability(Base):
    """The export's folder synchronisation failing after publication: the file is listed as published with its
    durability unconfirmed; no staging entry is reported."""

    def test_an_unsynchronised_export_is_listed_as_published_and_unconfirmed(self):
        import streaming_interchange
        for kind in ("streaming", "engine"):
            with self.subTest(writer=kind):
                self.out = os.path.join(self.root, "e_" + kind)
                target = os.path.join(self.out, "mining_result.json.gz")

                def write_result(sgpminer, mined, graphs, path, config, exclusive=False, dir_fd=None):
                    with open(path, "xb") as fh:                   # published; then its folder's fsync fails
                        fh.write(b"published")
                    base = streaming_interchange.DurabilityUnconfirmed if kind == "streaming" else \
                        sgpminer._publish.DurabilityUnconfirmed
                    error = base(sgpminer._publish.UNCONFIRMED.format(path, "Input/output error"))
                    error.path, error.published = path, True
                    raise error
                with mock.patch.object(cli.result_writer, "_write_result", write_result):
                    code, _, err = self.run_command("--export-interchange")
                self.assertEqual(code, 1)
                record = self.record()
                self.assertEqual(record["status"], "error")
                self.assertTrue(record["failure_reason"].startswith(
                    "the output files could not be completed; mining_result.json.gz: published, durability "
                    "unconfirmed: "), record["failure_reason"])
                self.assertNotIn("staging entry", record["failure_reason"])
                self.assertEqual(record["outputs"]["mining_result.json.gz"], {"sha256": None, "bytes": None})
                self.assertTrue(os.path.isfile(target))
                self.assertEqual(err, _out.STOPPED % record["failure_reason"])


class KernelMode(Base):
    """The command's files are created with mode 0666 through the kernel, which applies the umask and a default ACL as
    for any new file (v1.5's create); nothing changes the mode afterwards."""

    def test_the_files_get_the_mode_a_new_file_gets_under_a_default_acl(self):
        parent = os.path.join(self.root, "acl")
        os.mkdir(parent, 0o700)
        entries = ((0x01, 7), (0x04, 0), (0x20, 0))           # user rwx, group none, other none (ACL_UNDEFINED_ID)
        acl = struct.pack("<I", 2) + b"".join(struct.pack("<HHI", tag, perm, 0xFFFFFFFF) for tag, perm in entries)
        try:
            os.setxattr(parent, "system.posix_acl_default", acl)
        except (AttributeError, OSError) as error:
            self.skipTest("this file system has no default ACLs (%s)" % getattr(error, "strerror", error))
        self.out = os.path.join(parent, "out")
        self.assertEqual(self.run_command()[0], 0)
        probe = os.path.join(self.out, "probe")
        os.close(os.open(probe, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666))   # a new file, as v1.5 created one
        want = stat.S_IMODE(os.lstat(probe).st_mode)
        self.assertEqual(want, 0o600)                          # the default ACL decides, not 0666 less the umask
        for name in ("patterns.json", "arcs.json", "graph_patterns.json", "run_record.json"):
            with self.subTest(name=name):
                self.assertEqual(stat.S_IMODE(os.lstat(os.path.join(self.out, name)).st_mode), want)

    def test_the_command_changes_no_mode_after_creation(self):
        with open(cli.__file__, encoding="utf-8") as fh:
            text = fh.read()
        self.assertNotIn("fchmod", text)
        self.assertIn("mode=0o666", text)
