# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""PUB: the one publication mechanism of every save route (rc25).

One sequence for both writers, in the folder held from step 0 (hold_parent, below); a folder renamed or replaced,
or a working folder changed, after the hold never redirects the save:
  1. stage (E-rc25-41): an UNNAMED file (O_TMPFILE, 0600) in the held folder for the streaming writer; for the compiled
     writer, which writes by path, an unnamed file in a private 0700 folder reached through /proc/self/fd (E43), which
     the writer reaches through the folder's entry `result.json[.gz]`, a symbolic link to /proc/self/fd/<that file>
     (the writer's path and its gzip-by-suffix rule unchanged). Where an unnamed file cannot be made and reached, a
     named file inside the save's private 0700 folder (`Publication.private`, the ONE staging folder of both writers):
     the streaming writer's `staged-<hex>` (O_EXCL, 0600, O_NOFOLLOW; E11), or the compiled writer's file. No staged or
     temporary entry of either writer is ever made under a name in the caller's folder;
  2. fsync of the staged file;
  3. ONE bounded pass over the STORED file (1 MiB pieces): streaming (RAW), the SHA-256 of the stored bytes must equal
     the digest of the bytes written; compiled (SELF), the stored text (gzip: one member ending exactly at the end of
     the file) must pass the loader's content check; then the verified inode, and only it, is published;
  4. publication of the VERIFIED DESCRIPTOR (E-rc25-41), never of a name: exclusive, a hard link of the descriptor
     (linkat of /proc/self/fd/<fd>) at `name`, which fails if the name exists; where links are not supported, an atomic
     no-replace rename of the named staged file (RENAME_NOREPLACE), made only while the staged entry is the verified
     file and checked afterwards (a mismatch after it: nothing is moved back by name, the error says the name may refer
     to a file this save did not verify, published None), and only as the last resort an O_EXCL copy, fsynced and read
     once more (its raw SHA-256 must equal the verified file's; otherwise, or on a failure while it is filled, it is
     removed while `name` is still it, and the error states what the name holds afterwards). Replace (an ordinary
     save): a directory at `name` is refused (IsADirectoryError, as v1.5); the descriptor is linked under a new
     temporary name inside the save's private 0700 folder (both writers), and `name` is changed by exactly ONE rename,
     ever: the exchange with the temporary name
     (RENAME_EXCHANGE; RENAME_NOREPLACE when `name` did not exist), never retried and never undone. It is published
     only if `name` is then the verified file AND the displaced entry is the one sampled. Otherwise ReplaceInterfered
     is raised, with published/restored/left computed from identities, and nothing is moved back (a second rename by
     name could move another program's file): the original file stays under the temporary name, and the message states
     what is at `name` and at the temporary name, each with its path and condition (this save's verified file, the
     original file, another program's entry, nothing, or unknown). An observation that fails is reported as unknown
     (None), never as absent. Nothing but this save's verified file, or the sampled previous file confirmed displaced
     by an undisturbed save, is ever removed; another entry found at the temporary name is kept and reported by its
     path. The residual: Linux has no "replace this name by this descriptor", so a change by another process in that
     short interval is detected, not prevented; a change after the check, or between a check and a removal, is not
     seen (docs/MANUAL.md, "Staging, the stored-file check and publication");
  5. fsync of the folder: a failure AFTER the rename or link raises the route's DurabilityUnconfirmed and keeps the file
     (the v1.5 swallowed fsync, corrected; E-rc25-23).
A failure before step 4 completes removes the staged entry (only while its name is still this save's); the destination is
untouched. The writer is selected by
the caller; nothing is selected automatically. A stored file that does not verify raises the route's `fail` class;
operating-system errors before publication propagate unchanged after the cleanup.
Digests: commit() returns the SHA-256 of the bytes READ BACK; the in-memory digest of the bytes written is only the
reference it is compared with. The read-back follows an fsync and is normally served from the page cache: it shows
what the kernel returns for the file, not what the medium holds. Accidental concurrency only."""
import errno
import hashlib
import os
import stat
import warnings

CHUNK = 1 << 20
STREAMING = "streaming"         # writes bytes to Publication.fd; verified RAW
COMPILED = "compiled"           # writes a file by Publication.path; verified SELF
_OPEN = getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)

STORED_MISMATCH = "the stored file does not match what was written; nothing was published"
STORED_UNREADABLE = "the stored file could not be read back; nothing was published"
COPY_MISMATCH = "the published copy does not match the verified file; the copy was removed and nothing was published"
STAGE_UNAVAILABLE = "the engine's writer cannot write inside a private staging folder on this system; nothing was written"
PRIVATE_NOT_OURS = ("the save's private staging folder is not the folder it made (not a folder, another owner, or not "
                    "empty); nothing was written and that entry was left")
UNCONFIRMED = "published, durability unconfirmed: the folder of {} could not be synchronised ({})"
INTERFERED = ("{} was changed by another process while it was being replaced; it did not refer to the verified file "
              "afterwards: {}")
NOT_RESTORED = ("the rename replaced the entry that was there and cannot be undone; the name may refer to a file this "
                "save did not verify")
LEFT = "an entry this save did not make was found at its temporary name and kept: {}"
NOT_VERIFIED_CONTENT = "{} did not hold the verified file after the rename: {}; {}"
NO_PREVIOUS = "there was no file at that name when it was looked at before the rename"
PREVIOUS_REPLACED = "the entry found at that name before the rename was replaced by it, which cannot be undone"
NOT_VERIFIED_AT_NAME = ("the published name did not refer to the verified file after the rename; nothing was moved "
                        "back; {} may refer to a file this save did not verify; do not use it")
COPY_LEFT = "the copy did not verify and could not be removed; {} holds an unverified copy; do not use it"
COPY_OTHER = "the copy did not verify; an entry this save did not make is at {}; nothing of this save was published"
COPY_UNKNOWN = ("the copy did not verify and {} could not be checked afterwards; it may refer to a file this save did "
                "not verify; do not use it")
REPLACED_LATER = ("nothing was moved back (an entry another process put at the name is never moved); the name may "
                  "refer to a file this save did not verify; do not use it")
NOT_DETERMINED = "the state of the name could not be determined; do not use it"
NOT_RENAMED = ("{} was changed by another process before the one rename, which did not take place; nothing was moved and "
               "nothing was published")
ARRIVED = ("{} was changed by another process while it was being replaced: the entry at the temporary name after the "
           "rename was not the one found at the name just before; the one rename is never undone, so nothing was moved "
           "back")
KEPT_AFTER = ("{} was published; the original file could not be removed ({}) and is kept at {}; remove it when no save "
              "is running")
OTHER_AFTER = ("{} was published; the entry at {} was no longer the original file when it was to be removed, so it was "
               "kept ({})")
DISPLACED_UNKNOWN = ("{} refers to this save's verified file, but the entry the rename displaced could not be checked; "
                     "nothing was moved back")
LEFT_AFTER = "{} was published; {} was left in place ({}); remove it when no save is running"
UNCHECKED_BEFORE = "{} could not be checked before the rename; nothing was moved and nothing was published"
UNCHECKED_AFTER = "{} could not be checked after the rename; nothing was moved back"
AFTERWARDS = "{}. Afterwards: {}; {}"
RENAME_NOREPLACE, RENAME_EXCHANGE = 1, 2


class DurabilityUnconfirmed(Exception):
    """Published, but the folder fsync that makes the new name durable failed; the file is kept. Each package route
    family has its own class with its documented base (`class DurabilityUnconfirmed(_publish.DurabilityUnconfirmed,
    Error)`); the memory-saving writer's class has its own base. Its message and attributes (path, published True) are
    set once, by finish()."""


class ReplaceInterfered(Exception):
    """An ordinary (replacing) save found, after its one rename, that its name did not refer to the verified file or
    that the entry it displaced was not the one sampled (another process changed the staged or the destination entry
    in that interval), or found the name changed before the rename, which then did not take place. The rename is never
    undone and nothing is moved back: the original file stays under the temporary name. The message states what is at
    the name and at the temporary name, each with its path and condition. Each route family has its own class with
    this base and its route's class, as DurabilityUnconfirmed. Attributes (set by publish, each from the entries'
    identities): path, published (True: the name refers to the verified file; False: it does not; None: not
    observed), restored (True only where the rename did not take place and the name still holds the entry found there
    before; False otherwise; None: not observed), left (the absolute path of an entry that this save did not make, the
    original file or another program's entry, found, or not ruled out, at its temporary name, kept, also in a private
    folder, which is then kept; or None)."""


class _Bad(Exception):
    """A stored file that does not verify (converted to the route's class)."""


# ---- R52, the one gzip rule of every route (R51, the path conversion, is in __init__.py) ----

def gz_flag(path):
    """R52: on the path's file-system bytes: longer than '.gz' and ending with '.gz'."""
    raw = os.fsencode(path)
    return len(raw) > 3 and raw.endswith(b".gz")


# ---- step 0: the held folder (E41) ----

def hold_parent(parent, hold):
    """Step 0 of a library save: the path's own parent, opened once (the kernel resolves it; the flags of the writers'
    open), directly after the path is converted and before any input check or caller code, and kept in the caller's
    `hold` list until the save ends, so every later step writes into that folder. A failure to open it is recorded,
    not raised: it is raised by take_parent at the writer's established open point, after every input refusal."""
    try:
        hold.append(os.open(parent, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0)))
    except OSError as e:
        hold.append(e)


def take_parent(req):
    """(descriptor, opened here) of the request's parent at the writer's established open point: the folder held from
    step 0 (req.parent_fd; its recorded open failure is raised here, at that step), else, for a request made without a
    hold, req.parent opened now as before (the writer then closes it)."""
    held = getattr(req, "parent_fd", None)
    if isinstance(held, BaseException):
        raise held
    if held is not None:
        return held, False
    return os.open(req.parent, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0)), True


def release_parent(hold):
    """Closes the parent held by hold_parent (every save entry point calls it in `finally`, on every path)."""
    while hold:
        x = hold.pop()
        if not isinstance(x, BaseException):
            os.close(x)


# ---- the steps ----

def _new_name(make, prefix, digits):
    """make(prefix + `digits` random hex characters), retried on an existing name."""
    for _ in range(100):
        try:
            return make(prefix + os.urandom(digits // 2).hex())
        except FileExistsError:
            continue
    raise FileExistsError("no new staging name could be made")


def stage(dfd, prefix, digits=12, mode=0o600):
    """A new NAMED staged file in the held folder, opened read-write (the fallback where an unnamed one cannot be made),
    created with `mode` (the kernel applies the umask and a default ACL). (fd, name)."""
    return _new_name(lambda n: (os.open(n, os.O_RDWR | os.O_CREAT | os.O_EXCL | _OPEN, mode, dir_fd=dfd), n),
                     prefix, digits)


def _proc(fd):
    return "/proc/self/fd/%d" % fd


def _reachable(fd):
    """True if /proc/self/fd/<fd> leads to fd's own file (the link and the writer's path go through it)."""
    try:
        return os.path.samestat(os.stat(_proc(fd)), os.fstat(fd))
    except OSError:
        return False


def stage_unnamed(dfd, mode=0o600):
    """E-rc25-41: an UNNAMED staged file (O_TMPFILE, `mode`, default 0600, read-write; the kernel applies the umask and
    a default ACL) in the held folder `dfd`, reachable through /proc/self/fd; None where the system cannot make one or
    reach it (the named staging is used then)."""
    flag = getattr(os, "O_TMPFILE", 0)            # read when used (a system without it: the named staging)
    if not flag:
        return None
    try:
        fd = os.open(".", os.O_RDWR | flag | getattr(os, "O_CLOEXEC", 0), mode, dir_fd=dfd)
    except OSError:
        return None
    if _reachable(fd):
        return fd
    os.close(fd)
    return None


class _Unknown:
    """An observation that failed (not absence): equal to nothing, itself included, so it never matches an identity."""
    __slots__ = ()
    __hash__ = object.__hash__

    def __eq__(self, other):
        return False

    def __ne__(self, other):
        return True


UNKNOWN = _Unknown()
_ABSENT = (errno.ENOENT, errno.ENOTDIR)


def _ident(fd, dfd=None, name=None):
    """(st_dev, st_ino) of fd, or of the entry `name` in dfd (no link followed); None only if the entry is absent
    (ENOENT, ENOTDIR); UNKNOWN if it could not be observed (any other error), never taken as absent."""
    try:
        st = os.fstat(fd) if name is None else os.stat(name, dir_fd=dfd, follow_symlinks=False)
    except OSError as error:
        return None if name is not None and error.errno in _ABSENT else UNKNOWN
    return st.st_dev, st.st_ino


def _pieces(fd, h=None):
    """The bytes of fd from offset 0 to the end in pieces of at most CHUNK (pread: no shared position), each added to
    the hash `h` if given."""
    offset = 0
    while True:
        piece = os.pread(fd, CHUNK, offset)
        if not piece:
            return
        offset += len(piece)
        if h is not None:
            h.update(piece)
        yield piece


def verify_stored(fd, expected, gz=False, keep_raw=True):
    """The ONE bounded pass over the stored file held by fd; returns the raw SHA-256 of the stored bytes (SELF without
    `keep_raw`: None, not computed; only the exclusive copy fallback compares it). `expected`: RAW, the hex digest of the
    bytes written; SELF, the loader's content check, a callable given the stored text (decompressed when gz) that
    returns True only if the text's own content_sha256 matches it. _Bad on a mismatch."""
    raw = hashlib.sha256() if keep_raw or not callable(expected) else None
    if callable(expected):
        if gz:                                    # LOADER's one decompressor (L1b): one member, ending at the file's end
            from ._loadsplit import gunzip
            text = gunzip(_pieces(fd, raw), 1 << 64)
        else:
            text = _pieces(fd, raw)
        try:
            ok = expected(text) is True
            if ok:
                for _ in text:                    # the rest of the file: the raw digest and the gzip end
                    pass
        except OSError:
            raise
        except Exception:
            ok = False
        if not ok:
            raise _Bad()
        if raw is None:
            return None
    else:
        for _ in _pieces(fd, raw):
            pass
        if raw.hexdigest() != expected:
            raise _Bad()
    return raw.hexdigest()


def _remove_if(dfd, name, ident):
    """Removes the entry `name` in dfd only while it is still the inode `ident` (an entry this call made or found)."""
    try:
        if ident is not None and _ident(None, dfd, name) == ident:
            os.unlink(name, dir_fd=dfd)
    except OSError:
        pass


def _remove_own(dfd, name, fd):
    """Removes `name` only if it is still the inode held by fd (a file this call created)."""
    _remove_if(dfd, name, _ident(fd))


def _link_fd(fd, dfd, name):
    """E-rc25-41: the inode held by fd (the VERIFIED descriptor) gets the new name `name` in dfd: linkat of
    /proc/self/fd/<fd>, bound to the descriptor whatever happened to any name of it; FileExistsError if `name`
    exists (never replaced)."""
    os.link(_proc(fd), name, dst_dir_fd=dfd, follow_symlinks=True)


_renameat2_fn = []


def _renameat2(src_dfd, src, dfd, name, flags):
    """renameat2(2) with RENAME_NOREPLACE or RENAME_EXCHANGE (glibc 2.28 or later, through ctypes); OSError with the
    call's errno; NotImplementedError where the C library has no renameat2."""
    if not _renameat2_fn:
        try:
            import ctypes
            fn = ctypes.CDLL(None, use_errno=True).renameat2
            fn.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
            fn.restype = ctypes.c_int
        except (ImportError, OSError, AttributeError):
            fn = None
        _renameat2_fn.append(fn)
    fn = _renameat2_fn[0]
    if fn is None:
        raise NotImplementedError("renameat2")
    if fn(src_dfd, os.fsencode(src), dfd, os.fsencode(name), flags) != 0:
        import ctypes
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), name)


_UNSUPPORTED = (errno.EINVAL, errno.ENOSYS, getattr(errno, "ENOTSUP", errno.EINVAL), errno.EOPNOTSUPP)


class _CopyFailed(Exception):
    """The last-resort copy failed while it was filled or synced; `fd`: the copy's descriptor, still open (the caller
    removes the copy, reports what the name holds and closes it); the operating-system error is the cause."""

    def __init__(self, fd):
        super().__init__("the copy could not be filled or synced")
        self.fd = fd


def _copy_exclusive(src_fd, dfd, name):
    """The LAST-RESORT copy (only where neither a link nor a no-replace rename is supported): a NEW file `name` (O_EXCL)
    filled from the verified descriptor and fsynced; its descriptor. An operating-system error while filling or syncing
    it raises _CopyFailed with the copy still open, so the caller removes it and observes what the name holds afterwards,
    as for a copy that does not verify (_copy_outcome), and raises that same OSError with the report attached (a note;
    `published`, `left`); any other exception removes the copy (only while `name` is still
    the inode this call created: _remove_own) and propagates."""
    out = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | _OPEN, 0o666, dir_fd=dfd)
    try:
        for piece in _pieces(src_fd):
            view = memoryview(piece)
            while view:
                view = view[os.write(out, view):]
        os.fsync(out)
    except OSError as error:
        raise _CopyFailed(out) from error
    except BaseException:
        _remove_own(dfd, name, out)
        os.close(out)
        raise
    return out


def _copy_outcome(pub, out):
    """After a last-resort copy failed (its fill or sync, its check, or the name no longer being it): the copy is
    removed while the name is still it, then what the name holds is observed and returned as the route's error (absent:
    nothing published; this copy, unremoved, or an entry that could not be checked: published None; another entry:
    published False; `left`: the name's absolute path)."""
    _remove_own(pub.dfd, pub.name, out)
    at, mine = _ident(None, pub.dfd, pub.name), _ident(out)  # what the name holds after the removal, observed
    if at is None:
        error = pub.fail(COPY_MISMATCH)
        error.published, error.left = False, None
        return error
    if at == mine:
        error = pub.fail(COPY_LEFT.format(_shown(pub)))
        error.published, error.left = None, _absolute(pub)
    elif at is UNKNOWN or mine is UNKNOWN:
        error = pub.fail(COPY_UNKNOWN.format(_shown(pub)))
        error.published, error.left = None, _absolute(pub)
    else:
        error = pub.fail(COPY_OTHER.format(_shown(pub)))
        error.published, error.left = False, _absolute(pub)
    return error


def _publish_exclusive(pub, verified, raw):
    """Exclusive: a link of the verified descriptor; else RENAME_NOREPLACE of the named staged file, made only while it
    is the verified file and checked afterwards (never moved back by name); else the copy, whose failure reports what
    the name holds afterwards (absent: nothing published; this copy, unremoved, or an entry that could not be checked:
    published None; another entry: published False). Never replaces an existing name (FileExistsError)."""
    try:
        return _link_fd(pub.fd, pub.dfd, pub.name)
    except FileExistsError:
        raise
    except FileNotFoundError:                     # the verified file has no name left (its staged entry was replaced
        raise pub.fail(STORED_MISMATCH) from None  # or removed by another process): nothing is published
    except (OSError, NotImplementedError):
        pass
    if pub.named:                                 # a named staged file: the atomic no-replace rename (F10)
        if _ident(None, pub.sfd, pub.staged) != verified:     # the staged entry must be the verified file right before
            raise pub.fail(STORED_MISMATCH)                    # the rename: otherwise nothing is published
        try:
            _renameat2(pub.sfd, pub.staged, pub.dfd, pub.name, RENAME_NOREPLACE)
        except FileExistsError:
            raise
        except NotImplementedError:
            pass
        except OSError as e:
            if e.errno not in _UNSUPPORTED:
                raise
        else:
            pub.staged = None                     # the staged name is now the published one
            if _ident(None, pub.dfd, pub.name) != verified:      # renamed by name: the entry must be the verified one
                error = pub.fail(NOT_VERIFIED_AT_NAME.format(_shown(pub)))   # nothing is moved back by name (it
                error.published, error.left = None, _absolute(pub)           # could move another writer's file)
                raise error
            return None
    try:
        out = _copy_exclusive(pub.fd, pub.dfd, pub.name)
    except _CopyFailed as failed:                 # its fill or sync failed: removed and observed as below; the
        error = failed.__cause__                  # operating-system error is raised as before (an OSError), with the
        try:                                      # report of what the name holds attached
            report = _copy_outcome(pub, failed.fd)
        finally:
            os.close(failed.fd)
        error.published, error.left = report.published, report.left
        error.add_note(str(report))
        raise error from None
    try:
        verify_stored(out, raw)
        if _ident(None, pub.dfd, pub.name) != _ident(out):   # the name must still be the verified copy
            raise _Bad()
    except (_Bad, OSError):
        raise _copy_outcome(pub, out) from None
    finally:
        os.close(out)


def _absolute(pub):
    """The destination's absolute path: the held folder's current path and the name; where the held folder cannot be
    named, the caller's path made absolute."""
    try:
        return os.path.join(os.readlink(_proc(pub.dfd)), os.fsdecode(pub.name))
    except OSError:
        return os.path.abspath(os.fsdecode(pub.display))


def _shown(pub):
    """The destination in a report: its absolute path (_absolute), followed by the caller's spelling in parentheses
    where that differs."""
    full, given = _absolute(pub), os.fsdecode(pub.display)
    return full if full == given else "{} (given as {})".format(full, given)


def _where(pub, entry):
    """The absolute path of `entry` in the folder that holds the temporary name, for a report: this save's private
    folder by its own held descriptor (its current path, also after it was moved), else the held folder; where the
    folder cannot be named, the caller's folder."""
    held = pub.sfd if pub.folder is not None and pub.sfd is not None else None
    try:
        if held is not None:
            return os.path.join(os.readlink(_proc(held)), entry)
        base = os.readlink(_proc(pub.dfd))
    except OSError:
        base = os.path.dirname(os.path.abspath(os.fsdecode(pub.display)))
    return os.path.join(base, *((pub.folder, entry) if pub.folder is not None else (entry,)))


def _publish_replace(pub, verified):
    """Replace (an ordinary save): the verified descriptor linked under a new temporary name `bound-<hex>` in the
    save's private 0700 folder, for both writers (the streaming writer's unnamed file gets its private folder here; the
    named staged file itself, already in that folder, where a link cannot be made). `name` is sampled once without
    following a link: a directory is refused (IsADirectoryError, as v1.5's
    os.replace); then `name` is changed by exactly ONE rename, ever (RENAME_EXCHANGE; RENAME_NOREPLACE when `name` did
    not exist; os.replace only where renameat2 is not supported), never retried and never undone. Published only if
    `name` is then the verified file AND the entry displaced to the temporary name is the one sampled; otherwise
    ReplaceInterfered is raised (_report), with `published`, `restored` and `left` each computed from the entries'
    identities (an observation error: None, unknown). Nothing is moved back: the original file stays under the
    temporary name. Only this save's verified file, or the sampled previous file once confirmed displaced by an
    undisturbed save, is ever removed; any other entry found at the temporary name is kept and reported by its absolute
    path (`left`)."""
    if pub.folder is None:                        # the streaming writer's unnamed file: its private folder, made now
        pub.private()
    tdfd = pub.sfd
    try:
        tmp = _new_name(lambda n: (_link_fd(pub.fd, tdfd, n), n)[1], "bound-", pub.digits)
    except FileNotFoundError:                     # the verified file has no name left (its staged entry was replaced
        raise pub.fail(STORED_MISMATCH) from None  # or removed by another process): nothing is published
    except (OSError, NotImplementedError):
        if not pub.named:                         # unnamed and not linkable: nothing published
            raise
        tmp = pub.staged                          # the named staged file (checked below like any other entry)
    pub.bound = tmp
    pin = None
    try:                                          # the one look at the destination: opened first, identified by fstat
        pin, st = _look(pub.dfd, pub.name)        # of that descriptor (the entry looked at is the entry held)
    except OSError as error:
        if error.errno not in _ABSENT:            # not observed (not absent): nothing is moved
            raise _report(pub, tmp, NOT_DETERMINED + "; " + UNCHECKED_BEFORE.format(_shown(pub)), False, None,
                          UNKNOWN, None, verified) from None
        old = None
    else:
        if stat.S_ISDIR(st.st_mode):              # v1.5: os.replace refuses a file onto a directory
            if pin is not None:
                os.close(pin)
            raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), pub.display)
        old = st.st_dev, st.st_ino
    try:
        _rename_once(pub, tdfd, tmp, old, verified, pin)
    finally:
        if pin is not None:
            os.close(pin)


def _rename_once(pub, tdfd, tmp, old, verified, pin):
    """The one rename of the destination, ever, and the report of what it left (see _publish_replace)."""
    try:                                          # the one rename of the destination, ever
        _renameat2(tdfd, tmp, pub.dfd, pub.name, RENAME_NOREPLACE if old is None else RENAME_EXCHANGE)
    except (FileExistsError, FileNotFoundError):  # another process changed an entry since the sample: nothing moved
        at = _ident(None, pub.dfd, pub.name)
        if at is UNKNOWN:
            raise _report(pub, tmp, NOT_DETERMINED + "; " + NOT_RENAMED.format(_shown(pub)), False, None, at, old,
                          verified)
        raise _report(pub, tmp, NOT_RENAMED.format(_shown(pub)), False, None if old is None else at == old, at, old,
                      verified)
    except (OSError, NotImplementedError) as e:
        if isinstance(e, OSError) and e.errno not in _UNSUPPORTED:
            raise
        os.replace(tmp, pub.name, src_dir_fd=tdfd, dst_dir_fd=pub.dfd)  # no renameat2 here: the one rename, which
        pub.bound = None                                                 # cannot be undone; checked
        if tmp == pub.staged:
            pub.staged = None
        now = _ident(None, pub.dfd, pub.name)
        if now == verified:
            return
        now, seen = _same_bytes(pub)              # WSL drvfs: the renamed file is found only once it is closed
        if seen == "same":
            return
        if seen is None or now == verified:       # not determined (never "other content" for the verified inode)
            raise _report(pub, tmp, NOT_DETERMINED + "; " + UNCHECKED_AFTER.format(_shown(pub)), None, None, UNKNOWN,
                          old, verified)
        raise _report(pub, tmp, NOT_VERIFIED_CONTENT.format(_shown(pub), seen,
                                                            NO_PREVIOUS if old is None else PREVIOUS_REPLACED),
                      False, False, now, old, verified)
    now, displaced = _ident(None, pub.dfd, pub.name), _ident(None, tdfd, tmp)
    if now == verified and displaced == old:      # the gate: our file at the name, the sampled entry displaced
        if old is not None:
            _remove_original(pub, tdfd, tmp, old, pin)   # the previous file, confirmed displaced, only while still it
        pub.bound = None
        if tmp == pub.staged:
            pub.staged = None
        return
    # never a second rename by name (it could move another program's file): only the report below
    if now is UNKNOWN:
        lead, published, restored = NOT_DETERMINED + "; " + UNCHECKED_AFTER.format(_shown(pub)), None, None
    elif now != verified:
        lead, published, restored = INTERFERED.format(_shown(pub), REPLACED_LATER), False, False
    elif displaced is UNKNOWN:
        lead, published, restored = DISPLACED_UNKNOWN.format(_shown(pub)), True, False
    else:                                         # this save's file at the name, another entry displaced: kept there
        lead, published, restored = ARRIVED.format(_shown(pub)), True, False
    raise _report(pub, tmp, lead, published, restored, now, old, verified, displaced)


def _same_bytes(pub):
    """The fallback rename's confirmation where the name is not the verified inode (WSL drvfs gives a renamed file a
    new inode number and cannot find it by name while it is still open). The save's descriptor of the verified file is
    closed; the name is looked at first (_look, without opening a special file), and only a regular file is opened
    (O_NONBLOCK, no link followed) and hashed; that file is the result only if the name still denotes the file hashed
    and its SHA-256 is the verification pass's (pub.digest). (identity at the name, "same", or what is there instead;
    None: not determined, after any error or a change of the name). Nothing is moved, renamed or removed."""
    try:
        os.close(pub.fd)
    except OSError:
        pass
    pub.fd = None
    try:
        pin, st = _look(pub.dfd, pub.name)
        if pin is not None:                       # closed at once: no descriptor of the name is open when it is read
            os.close(pin)
    except OSError as error:
        return (None, "nothing is there") if error.errno in _ABSENT else (UNKNOWN, None)
    if not stat.S_ISREG(st.st_mode):
        return (st.st_dev, st.st_ino), "an entry that is not a regular file is there"
    try:
        fd = os.open(pub.name, os.O_RDONLY | os.O_NONBLOCK | _OPEN, dir_fd=pub.dfd)
        try:
            seen, digest = _ident(fd), _sha256(fd)
        finally:
            os.close(fd)
    except OSError:
        return UNKNOWN, None
    if not seen == (st.st_dev, st.st_ino) == _ident(None, pub.dfd, pub.name):
        return UNKNOWN, None
    return seen, "same" if digest == pub.digest else "its content is not the verified file's"


def _sha256(fd):
    h = hashlib.sha256()
    for _ in _pieces(fd, h):
        pass
    return h.hexdigest()


_UNSEEN = object()
_O_PATH = getattr(os, "O_PATH", 0)


def _look(dfd, name):
    """(held descriptor or None, stat) of the entry `name` in dfd, no link followed. Where O_PATH exists the entry is
    opened FIRST and its identity and type are taken from fstat of that descriptor: the entry looked at is the entry
    held, and its (device, inode) cannot be freed and given to another file while held. Elsewhere: os.stat, unheld."""
    nofollow = getattr(os, "O_NOFOLLOW", 0)        # read when used; without it an O_PATH open would follow a link
    if not _O_PATH or not nofollow:
        return None, os.stat(name, dir_fd=dfd, follow_symlinks=False)
    # the ONE observation: its error is the by-name look's (absent: ENOENT or ENOTDIR; any other error: unknown, the
    # save stops before its rename); a link is held as itself (O_NOFOLLOW with O_PATH), as stat without following
    fd = os.open(name, _O_PATH | nofollow | getattr(os, "O_CLOEXEC", 0), dir_fd=dfd)
    try:
        return fd, os.fstat(fd)
    except BaseException:
        os.close(fd)
        raise


def _remove_original(pub, tdfd, tmp, old, pin):
    """After an undisturbed replacement: the original, displaced to `tmp`, is removed only while `tmp` is still it
    (the original is held through `pin` where O_PATH exists, so its identity cannot be taken by another file). Linux
    cannot remove a name through a descriptor: a change of `tmp` in the instant between that check and the removal is
    neither prevented nor detected (the entry then at `tmp` is removed). A removal that fails, or an entry at `tmp`
    that is no longer the original (kept), is reported as a RuntimeWarning with the path and condition, emitted by
    commit after the folder sync (pub.later); the publication stands."""
    where = _where(pub, tmp)
    at = _ident(None, tdfd, tmp)
    if at is None:
        return                                    # nothing is there any more (removed by another program)
    if at != old:
        pub.later.append(OTHER_AFTER.format(_shown(pub), where, "could not be checked (unknown)" if at is UNKNOWN else
                                            "an entry another program made"))
        return
    try:
        os.unlink(tmp, dir_fd=tdfd)
    except FileNotFoundError:
        return
    except OSError as error:
        now = _ident(None, tdfd, tmp)
        if now == old:
            pub.later.append(KEPT_AFTER.format(_shown(pub), error.strerror or str(error), where))
        elif now is not None:
            pub.later.append(OTHER_AFTER.format(_shown(pub), where, "could not be checked (unknown)" if now is UNKNOWN
                                                else "an entry another program made"))
        return


def _at_name(pub, at, old, verified):
    """What is at the destination, with its absolute path and condition (from the identity observed)."""
    name = _shown(pub)
    if at is UNKNOWN:
        return "{} could not be checked (unknown); it may refer to a file this save did not verify; do not use it" \
            .format(name)
    if at is None:
        return "nothing is at {}; this save's file was not published".format(name)
    if at == verified:
        return "{} refers to this save's verified file".format(name)
    if at == old:
        return ("{} holds the original file (the one found there before the rename); this save's file was not "
                "published".format(name))
    return ("{} holds an entry another program made, which this save did not verify; do not use it as this save's "
            "output; this save's file was not published".format(name))


def _at_temporary(pub, tmp, at, old, verified):
    """What is at the temporary name, with its absolute path and condition (from the identity observed)."""
    where = _where(pub, tmp)
    if at is UNKNOWN:
        return "the temporary name {} could not be checked (unknown); whatever is there is kept".format(where)
    if at is None:
        return "nothing is at the temporary name {}".format(where)
    if at == verified:
        return "this save's verified file is at the temporary name {}, which this save removes".format(where)
    if at == old:
        return ("the original file (the one found at {} before the rename) is at the temporary name {}, kept, never "
                "removed".format(_shown(pub), where))
    return "an entry another program made is at the temporary name {}, kept, never removed".format(where)


def _keep(pub, tmp, at_tmp, verified):
    """After a mismatch: only this save's verified file at tmp is removed (by _release); any other entry there (or one
    that could not be observed) is kept, with the private folder that holds it."""
    pub.bound = tmp if at_tmp == verified else None
    if at_tmp is not None and at_tmp != verified:
        pub.keep = True
        if tmp == pub.staged:
            pub.staged = None


def _left(pub, tmp, at_tmp, verified):
    return _where(pub, tmp) if at_tmp is not None and at_tmp != verified else None


def _report(pub, tmp, lead, published, restored, at_name, old, verified, at_tmp=_UNSEEN):
    """The route's ReplaceInterfered: `lead`, then what is at the name and at the temporary name, each with its path
    and condition, from the identities observed (the temporary name is observed here unless given). Nothing is moved;
    the entry at the temporary name is kept unless it is this save's verified file (removed by _release, only while
    it is still that file)."""
    if at_tmp is _UNSEEN:
        at_tmp = _ident(None, pub.sfd, tmp)
    _keep(pub, tmp, at_tmp, verified)
    left = _left(pub, tmp, at_tmp, verified)
    error = pub.interfered(AFTERWARDS.format(lead, _at_name(pub, at_name, old, verified),
                                             _at_temporary(pub, tmp, at_tmp, old, verified)))
    error.path, error.published, error.restored, error.left = pub.display, published, restored, left
    if left is not None:
        error.add_note(LEFT.format(left))
    return error


def finish(dfd, path, unconfirmed, shown=None):
    """After publication: fsync of the held folder; a failure is raised as `unconfirmed`, never swallowed. `shown`: the
    destination as reports show it (default: `path`)."""
    try:
        os.fsync(dfd)
    except OSError as error:
        failure = unconfirmed(UNCONFIRMED.format(path if shown is None else shown, error.strerror or str(error)))
        failure.path, failure.published = path, True
        raise failure from error


# ---- the context every save route uses ----

class Publication:
    """One publication into the HELD folder `dfd` under the plain name `name`; `display` is the caller's path, used in
    messages.

        with Publication(dfd, name, writer=STREAMING, exclusive=False, fail=E, unconfirmed=DU, interfered=RI,
                         display=p) as pub:
            os.write(pub.fd, data)
            stored = pub.commit(file_h)                 # the digest of the bytes written
        with Publication(dfd, name, writer=COMPILED, ..., staged="concept_set.json") as pub:
            engine_write(pub.path)                      # /proc/self/fd/<private folder>/<staged>[.gz]
            pub.commit(loader_check)                   # engine_write runs in try/finally: pub.written()

    `prefix`: the private folder's prefix (both writers; default '.sgp-stage-', the command's exports '.sgp-export-').
    Every staged or temporary entry of a save is inside that private 0700 folder: the compiled writer's always; the
    streaming writer's named staged file (only where an unnamed file cannot be made) and the temporary name of a
    replacing save (the folder is then made when it is first needed). `digits`: the random suffix length of the names
    inside it (12; a library save keeps 8). `mode`: the creation mode of the
    STREAMING staged file (default 0600; the command passes 0666, so the kernel applies the umask and a default ACL as
    for any new file). `interfered`: the route's
    ReplaceInterfered class (default: this module's). Leaving the block without a successful commit removes the staged
    entry (E-rc25-23: on the exclusive and held-folder streaming routes too), only while its name is still this
    save's; a staging link left after publication is removed too."""

    def __init__(self, dfd, name, *, writer, exclusive, fail, unconfirmed, display, prefix=None, digits=12,
                 staged="result.json", unavailable=STAGE_UNAVAILABLE, interfered=ReplaceInterfered, mode=0o600):
        if writer not in (STREAMING, COMPILED):
            raise ValueError("Publication: writer must be STREAMING or COMPILED")
        self.dfd, self.name, self.writer, self.exclusive, self.display = dfd, name, writer, exclusive, display
        self.fail, self.unconfirmed, self.unavailable, self.interfered = fail, unconfirmed, unavailable, interfered
        self.prefix, self.digits, self.mode = prefix, digits, mode
        self.staged = staged + (".gz" if gz_flag(name) else "")
        self.fd = self.folder = self.sfd = self.path = None
        self.own = self.bound = None               # the staged entry's identity; a temporary name of ours
        self.keep = False                          # True: an entry this save did not make is in its private folder
        self.named = False                         # True: the staged entry is the staged file itself (not a link)
        self.later = []                            # cleanup reports after a publication, emitted after the folder sync

    def __enter__(self):
        if self.writer == STREAMING:
            mode = {} if self.mode == 0o600 else {"mode": self.mode}   # the library's call unchanged (0600)
            self.fd = stage_unnamed(self.dfd, **mode)
            if self.fd is not None:
                self.staged = None                 # unnamed: there is no entry to change or remove
                return self
            try:                                   # the named fallback: inside the save's private 0700 folder
                self.private()
                self.fd, self.staged = stage(self.sfd, "staged-", self.digits, **mode)
                self.own, self.named = _ident(self.fd), True
            except BaseException as error:
                self._release(error)
                raise
            return self
        try:
            self.private()
            if not _reachable(self.sfd):           # E43: the same folder through /proc/self/fd
                raise OSError(self.unavailable)
            self.fd = stage_unnamed(self.sfd)     # E-rc25-41: the writer reaches the unnamed file through a link
            if self.fd is not None:
                os.symlink(_proc(self.fd), self.staged, dir_fd=self.sfd)
                self.own = _ident(None, self.sfd, self.staged)
        except BaseException as error:
            self._release(error)
            raise
        self.path = "/proc/self/fd/%d/%s" % (self.sfd, self.staged)
        return self

    def private(self):
        """The save's private staging folder, the ONE of both writers: made in the held folder with a new name (`prefix`,
        default '.sgp-stage-', and 12 random hex characters; mode 0700, so only this user can enter it) and held open
        (sfd); its staged and temporary entries are reached through that descriptor and removed with it (_release).
        The folder held must be the one made, checked through that descriptor: a folder, empty, and owned by this user
        (its st_uid is the effective user ID); otherwise OSError (PRIVATE_NOT_OURS) and nothing in it is used, made or
        removed. A private folder that does not belong to the saving user is refused; mounts that report another owner
        for the user's new folders are not supported for saving. Its mode is set to 0700
        where the filesystem keeps modes; a filesystem that reports a fixed mode (WSL drvfs, FAT, exFAT) is not refused
        for it. An error of the open, fstat or listing is raised as itself."""
        self.sfd = None
        self.folder = _new_name(lambda n: (os.mkdir(n, 0o700, dir_fd=self.dfd), n)[1], self.prefix or ".sgp-stage-", 12)
        self.sfd = os.open(self.folder, os.O_RDONLY | os.O_DIRECTORY | _OPEN, dir_fd=self.dfd)
        held = os.fstat(self.sfd)
        if not (stat.S_ISDIR(held.st_mode) and held.st_uid == os.geteuid() and not os.listdir(self.sfd)):
            os.close(self.sfd)                     # another entry took its name: never used, never removed
            self.sfd, self.folder = None, None
            raise OSError(PRIVATE_NOT_OURS)
        if stat.S_IMODE(held.st_mode) != 0o700:   # where the filesystem keeps modes (as far as it honours a chmod)
            try:
                os.fchmod(self.sfd, 0o700)
            except OSError:
                pass

    def written(self):
        """COMPILED, named fallback (the writer writes by name; there is no descriptor of its file): records the
        (device, inode) of the entry the writer left at the staged name (no link followed), sampled once right after the
        writer returned or raised. Only that entry is ever removed or committed (commit still requires a regular file);
        an entry there that is not it is left, the private folder kept and its path reported. A no-op on every other
        route."""
        if self.writer != COMPILED or self.fd is not None or self.own is not None or self.sfd is None \
                or self.staged is None:
            return
        try:
            st = os.stat(self.staged, dir_fd=self.sfd, follow_symlinks=False)
        except OSError:
            return
        self.own = (st.st_dev, st.st_ino)

    def commit(self, expected):
        """Steps 2-5. `expected`: the digest of the bytes written (STREAMING) or the loader's check (COMPILED).
        Returns the SHA-256 of the stored bytes read back (COMPILED replace: None; it is kept for the fallback rename's
        confirmation only)."""
        if not (callable(expected) if self.writer == COMPILED else type(expected) is str):
            raise ValueError("commit: STREAMING takes the written bytes' digest, COMPILED the loader's check")
        if self.writer == COMPILED:                # the file the writer wrote: the unnamed one (held since staging), or
            other = False                          # the named one opened once, never via a link; a regular file; its
            try:                                   # open or fsync failing is the route's class (v1.5's T-READBACK)
                if self.fd is None:
                    self.fd = os.open(self.staged, os.O_RDONLY | os.O_NONBLOCK | _OPEN, dir_fd=self.sfd)
                    seen, self.own, self.named = self.own, _ident(self.fd), True
                    if seen is not None and seen != self.own:   # not the file the writer left (written())
                        self.own, other = seen, True
                if not other and not stat.S_ISREG(os.fstat(self.fd).st_mode):
                    raise OSError()
                if not other:
                    os.fsync(self.fd)
            except OSError:
                raise self.fail(STORED_UNREADABLE) from None
            if other:                              # nothing is published; that entry is left and reported
                raise self.fail(STORED_MISMATCH)
        else:
            os.fsync(self.fd)
        raw = True                                 # the stored bytes' digest: the fallback rename's confirmation
        try:
            stored = verify_stored(self.fd, expected, self.writer == COMPILED and gz_flag(self.staged), raw)
        except _Bad:
            raise self.fail(STORED_MISMATCH) from None
        except OSError:
            raise self.fail(STORED_UNREADABLE) from None
        verified = _ident(self.fd)                 # the inode the pass read: the one published (by its descriptor)
        if verified is None:
            raise self.fail(STORED_MISMATCH)
        self.digest = stored
        if self.exclusive:
            _publish_exclusive(self, verified, stored)
        else:
            _publish_replace(self, verified)
        self._release(None, published=True)        # a remaining staging link or folder; the file is published
        try:
            finish(self.dfd, self.display, self.unconfirmed, _shown(self))
        except BaseException as failure:          # the cleanup reports go with the durability error
            for text in self.later:
                failure.add_note(text)
            raise
        later, self.later = self.later, []
        for text in later:                        # after the sync: a warning made an error cannot pre-empt it
            warnings.warn(text, RuntimeWarning, stacklevel=2)
        return stored if self.exclusive or self.writer != COMPILED else None

    def _release(self, error, published=False):
        """Closes the staged descriptor and removes this publication's staged entry, temporary name and private folder,
        each only while its name is still this save's (the private folder only while its name is the folder held; an
        absent entry is ignored; a failure before publication is noted on `error`; after a publication, `published`,
        an entry or folder left in place is reported in self.later, emitted by commit after the folder sync)."""
        verified = _ident(self.fd) if self.fd is not None else None
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        steps, private = [], self.folder is not None       # private: entries of this save's own 0700 folder
        if self.bound is not None and self.bound != self.staged and verified is not None:   # only the verified file
            steps.append((self.bound, self.sfd, verified))
        if self.staged is not None and self.sfd is not None and (self.own is not None or private):
            steps.append((self.staged, self.sfd, self.own))     # None: written() saw no file of the writer's
        for entry, dfd, ident in steps:
            try:
                now = _ident(None, dfd, entry)
                if now is not None and now == ident:
                    os.unlink(entry, dir_fd=dfd)
                elif now is not None and private and entry == self.staged:   # not confirmed as this save's: left
                    self.keep = True
                    if error is not None:
                        error.add_note("an entry not confirmed as this save's was left: " + _where(self, entry))
                    elif published:
                        self.later.append(LEFT_AFTER.format(_shown(self), _where(self, entry),
                                                            "not confirmed as this save's"))
            except FileNotFoundError:
                pass
            except OSError as failure:
                if error is not None:
                    error.add_note("a private staging file or folder could not be removed")
                elif published:
                    self.later.append(LEFT_AFTER.format(_shown(self), _where(self, entry), "it could not be removed: "
                                                        + (failure.strerror or str(failure))))
        if self.folder is not None and self.keep:
            if error is not None:
                error.add_note("the private folder was kept: " + _where(self, ""))
            elif published and not self.later:    # once: an earlier report already names an entry in it
                self.later.append(LEFT_AFTER.format(_shown(self), _where(self, ""), "the private folder was kept"))
        elif self.folder is not None:             # removed only while its name is still the folder held (sfd)
            held = _ident(self.sfd) if self.sfd is not None else None
            at = _ident(None, self.dfd, self.folder)
            try:
                if held is not None and at == held:
                    os.rmdir(self.folder, dir_fd=self.dfd)
                elif at is not None:
                    raise OSError("not confirmed as this save's private folder")
            except FileNotFoundError:
                pass
            except OSError as failure:
                if error is not None:
                    error.add_note("a private staging file or folder could not be removed")
                elif published and not self.later:   # once: an earlier report already names an entry in it
                    self.later.append(LEFT_AFTER.format(_shown(self), _where(self, ""), "the private folder could not "
                                                        "be removed: " + (failure.strerror or str(failure))))
        if self.folder is not None and self.sfd is not None:
            os.close(self.sfd)
        self.staged = self.folder = self.sfd = self.bound = None
        self.keep = False

    def __exit__(self, kind, error, trace):
        if self.staged is not None or self.folder is not None or self.fd is not None:
            self._release(error)
        return False
