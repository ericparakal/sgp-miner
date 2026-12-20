# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The engine file check (E1: one explicit extension file; the behaviour is described in docs/MANUAL.md).

Before `import sgpminer`, the launcher, the test runner and `RUN_ME.sh` call `_load_selected_engine`: ONE named file is
read by the one open rule (`_read_regular`), its SHA-256 compared, and THAT file loaded with `ExtensionFileLoader` as
`sgpminer._sgpminer` from a sealed in-memory copy of it (memfd: the file is copied into it while it is hashed, then
sealed against any change), through /proc/self/fd/N, so the bytes hashed are the bytes loaded and mapped (the copy's inode
confirmed in /proc/self/maps; fail closed: where /proc/self/fd/N does not lead to the copy, nothing is loaded); nothing
searches for it. Bundled: the file named in `engine/BUNDLED_ENGINE.sha256` (one line:
64 lower-case hex digits, optionally two spaces or " *" and `prebuilt/sgpminer/_sgpminer<suffix>`; at most 4,096 bytes),
in real folders (no link), at most 64 MiB. `SGP_MINER_ENGINE_DIR` (E-rc25-15, -31): the first existing entry
`<dir>/sgpminer/_sgpminer<suffix>` in `EXTENSION_SUFFIXES` order, which must be a regular file. BUNDLED_MISMATCH: a
refused digest file or name, or another SHA-256; any other error: `_EngineLoadError` (one fixed text, exit code 2, no
path). `_check_loaded_engine`, once, just before mining, returns the digest recorded at that load after confirming the
module, its mapping and that its path still names the loaded inode (otherwise CHANGED); a module loaded otherwise is
checked by hashing the file at its path; a file's own hash never authorises it. The run record (version 7) sets `module_dir` and `extension_file` to null.

LIMIT: the digest is of the bytes copied into the sealed copy that was then loaded; a later change of the file does not
change them. Where /proc/self/fd or a sealed in-memory file cannot be used, the engine is not loaded (no load by path). A
module loaded otherwise (a plain import) is checked by hashing the file at its path, which can't rule out a later change.
So this check catches accidental mismatches only: it is not security, and it must never be described as more than a
check of that file.
"""
import hashlib
import importlib.machinery
import importlib.util
import os
import re
import stat
import sys

RECORD_FOLDER_AND_FILE_NAME = None      # module_dir and extension_file are null in version 7
LIMIT = ("the SHA-256 is of the file found at the loaded module's path when it was checked, before mining; a file "
         "replaced after loading can't be ruled out, so this does not show which exact bytes ran")

MATCHED = "matched"
NOT_MATCHED = "not matched to an authorised engine"
BUNDLED_LABEL = "bundled prebuilt engine (CPython 3.12, Linux x86-64)"
VARIABLE = "SGP_MINER_ENGINE_DIR"
UNIDENTIFIED = "the loaded engine could not be identified"
OUTSIDE = "the loaded engine is not in the selected engine folder"
SEVERAL = "more than one engine is loaded"
BUNDLED_MISMATCH = "the bundled engine does not match its expected SHA-256"
CHANGED = "the engine file changed during the tests"
FILE_OUTSIDE = "the engine file is not in the selected engine folder"
FILE_UNREADABLE = "the engine file could not be read"
LOAD_REFUSED = "the engine could not be imported"
MODULE = "sgpminer._sgpminer"
_DIGEST_LINE = re.compile(r"([0-9a-f]{64})(?:(?:  | \*)([!-~]+))?\n?")  # one line: digest, optional name, nothing else
_DIGEST_FILE_LIMIT = 4096
_ENGINE_NAME = re.compile(r"prebuilt/sgpminer/(_sgpminer\.[!-.0-~]+)")    # the bundled engine file's name, no further '/'
_ENGINE_FILE_LIMIT = 64 << 20                                             # 64 MiB; the bundled engine file is about 1 MB
_FLAGS = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)


class _EngineFileError(Exception):
    """The check refused. str() is one of the fixed messages above; none shows a path."""


class _EngineLoadError(Exception):
    """The engine file could not be checked or loaded (any error other than a digest refusal). str() is LOAD_REFUSED."""


class _Held(int):
    """The descriptor of a sealed in-memory copy (an int, closed by the caller); `file`: (st_dev, st_ino) of the file it
    was copied from."""


_MFD_CLOEXEC, _MFD_ALLOW_SEALING = 1, 2                       # Linux memfd_create(2) flags
_F_ADD_SEALS, _F_SEALS = 1033, 1 | 2 | 4 | 8                  # fcntl(2): F_SEAL_SEAL, _SHRINK, _GROW, _WRITE


def _sealed_copy(name):
    """A new in-memory file (memfd_create(2); os.memfd_create, or the C library's where this Python lacks it) named
    `name` (shown in /proc/self/maps as /memfd:NAME) that can be sealed. ValueError where the system cannot make one."""
    try:
        if hasattr(os, "memfd_create"):
            return os.memfd_create(name, _MFD_CLOEXEC | _MFD_ALLOW_SEALING)
        import ctypes
        fn = ctypes.CDLL(None, use_errno=True).memfd_create
        fn.argtypes, fn.restype = (ctypes.c_char_p, ctypes.c_uint), ctypes.c_int
        fd = fn(os.fsencode(name), _MFD_CLOEXEC | _MFD_ALLOW_SEALING)
        if fd < 0:
            raise OSError(ctypes.get_errno(), "memfd_create")
        return fd
    except (ImportError, AttributeError, OSError):
        raise ValueError("no sealed in-memory copy on this system") from None


def _seal(fd):
    """Seals the in-memory copy against any later change (write, shrink, grow, further seals). ValueError if refused."""
    import fcntl
    try:
        fcntl.fcntl(fd, _F_ADD_SEALS, _F_SEALS)
    except OSError:
        raise ValueError("the in-memory copy could not be sealed") from None


def _read_regular(path, limit=None, keep=False, hold=None):
    """The one open rule for every file read here: a regular file by lstat (a link, a folder, a pipe or a device is
    refused before it is opened), opened without following a link and without waiting, the same regular file once open,
    at most `limit` bytes. Returns (SHA-256, the bytes if `keep`); with a list `hold`, the bytes are copied, while they
    are hashed, into a new in-memory file that is then sealed, and its descriptor (a _Held, with the file's identity)
    is appended to `hold` (the caller closes it): the hashed bytes are the bytes held. Raises OSError, or ValueError for
    a refusal."""
    named = os.lstat(path)
    if not stat.S_ISREG(named.st_mode) or (limit is not None and named.st_size > limit):
        raise ValueError("not a regular file within the limit")
    digest, data, size = hashlib.sha256(), [], 0
    copy = _sealed_copy(os.path.basename(path)) if hold is not None else None
    try:
        with os.fdopen(os.open(path, _FLAGS), "rb") as fh:
            opened = os.fstat(fh.fileno())
            if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (named.st_dev, named.st_ino):
                raise ValueError("not the regular file looked at")
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                size += len(chunk)
                if limit is not None and size > limit:
                    raise ValueError("longer than the limit")
                digest.update(chunk)
                if keep:
                    data.append(chunk)
                if copy is not None:
                    view = memoryview(chunk)
                    while view:
                        view = view[os.write(copy, view):]
        if copy is not None:
            _seal(copy)
            held = _Held(copy)
            held.file = (named.st_dev, named.st_ino)
            hold.append(held)
            copy = None
    finally:
        if copy is not None:
            os.close(copy)
    return digest.hexdigest(), b"".join(data) if keep else None


def _bundled_dir(root):
    return os.path.join(root, "engine", "prebuilt")


def _select_engine_dir(root, environ=None):
    """(folder, how it was chosen). The variable if set and not empty, else the bundled folder. No path in the label."""
    environ = os.environ if environ is None else environ
    chosen = environ.get(VARIABLE)
    if chosen:
        return os.path.abspath(chosen), VARIABLE
    return _bundled_dir(root), BUNDLED_LABEL


def _bundled_entry(root):
    """(SHA-256, file name or None) from engine/BUNDLED_ENGINE.sha256, or None if it is refused (module docstring)."""
    try:
        line = _DIGEST_LINE.fullmatch(_read_regular(os.path.join(root, "engine", "BUNDLED_ENGINE.sha256"),
                                                    _DIGEST_FILE_LIMIT, keep=True)[1].decode("ascii"))
    except (OSError, ValueError):
        return None
    return (line.group(1), line.group(2)) if line else None


def _expected_bundled(root):
    entry = _bundled_entry(root)
    return entry[0] if entry else None


def _bundled_engine_file(root, hold=None):
    """The bundled engine: (absolute path, SHA-256) of the one named file; nothing is loaded. _EngineFileError
    (BUNDLED_MISMATCH) or _EngineLoadError, as the module docstring says; a name for another Python is refused before
    the engine file is looked at."""
    entry = _bundled_entry(root)
    name = _ENGINE_NAME.fullmatch(entry[1]) if entry and entry[1] else None
    if name is None:
        raise _EngineFileError(BUNDLED_MISMATCH)
    if name.group(1) not in ["_sgpminer" + s for s in importlib.machinery.EXTENSION_SUFFIXES]:
        raise _EngineLoadError(LOAD_REFUSED)                          # not a file this Python can load
    engine = os.path.join(os.path.realpath(root), "engine")
    folders = (engine, os.path.join(engine, "prebuilt"), os.path.join(engine, "prebuilt", "sgpminer"))
    path = os.path.join(folders[2], name.group(1))
    try:
        if not all(stat.S_ISDIR(os.lstat(folder).st_mode) for folder in folders):   # a link, even to a folder: refused
            raise ValueError("not a folder")
        sha256 = _read_regular(path, _ENGINE_FILE_LIMIT, hold=hold)[0]
    except (OSError, ValueError):
        raise _EngineLoadError(LOAD_REFUSED) from None
    if sha256 != entry[0]:
        raise _EngineFileError(BUNDLED_MISMATCH)
    return path, sha256


def _engine_file(root, environ=None, hold=None):
    """(path, SHA-256) of the selected engine file, nothing loaded (with a list `hold`: the hashed descriptor appended,
    as _read_regular). Raises _EngineFileError or _EngineLoadError (also for a variable's folder with no entry
    `sgpminer/_sgpminer<suffix>`: no extension module, E-rc25-15)."""
    chosen, how = _select_engine_dir(root, environ)
    if how != VARIABLE:
        return _bundled_engine_file(root, hold)
    folder = os.path.join(chosen, "sgpminer")
    if not os.path.realpath(folder).startswith(os.path.realpath(chosen) + os.sep):
        raise _EngineFileError(FILE_OUTSIDE)
    for suffix in importlib.machinery.EXTENSION_SUFFIXES:
        path = os.path.join(folder, "_sgpminer" + suffix)
        try:
            os.lstat(path)
            break
        except (FileNotFoundError, NotADirectoryError):
            continue                                                  # certainly no such entry
        except OSError:
            raise _EngineFileError(FILE_UNREADABLE) from None         # an entry that can't be looked at is not absent
    else:
        raise _EngineLoadError(LOAD_REFUSED)
    try:
        sha256 = _read_regular(path, hold=hold)[0]
    except ValueError:
        raise _EngineLoadError(LOAD_REFUSED) from None               # not an extension file (E-rc25-15, -31)
    except OSError:
        raise _EngineFileError(FILE_UNREADABLE) from None
    if os.path.realpath(chosen) == os.path.realpath(_bundled_dir(root)) and _expected_bundled(root) != sha256:
        raise _EngineFileError(BUNDLED_MISMATCH)
    return path, sha256


_LOADED = {}     # the engine loaded by _load_selected_engine: module, ident (the loaded copy's (st_dev, st_ino)), file
#                  (the engine file's (st_dev, st_ino) when it was hashed), SHA-256


def _mapped(ident):
    """True if /proc/self/maps maps the inode `ident` ((st_dev, st_ino)) into this process."""
    want = "%02x:%02x %d" % (os.major(ident[0]), os.minor(ident[0]), ident[1])
    with open("/proc/self/maps", encoding="ascii", errors="replace") as fh:
        return any(" ".join(line.split()[3:5]) == want for line in fh)


def _mapped_engine_files():
    """The resolved paths of the engine files (`_sgpminer*`) mapped into this process: a file mapped by its path, and
    the engine loaded by _load_selected_engine (its sealed copy is what is mapped) by the path it was checked at. For
    the tests and the diagnostics that look for the loaded engine in /proc/self/maps."""
    loaded = "%02x:%02x %d" % (os.major(_LOADED["ident"][0]), os.minor(_LOADED["ident"][0]), _LOADED["ident"][1]) \
        if _LOADED else None
    found = set()
    with open("/proc/self/maps", encoding="ascii", errors="replace") as fh:
        for line in fh:
            fields = line.split(None, 5)
            if len(fields) < 6:
                continue
            where = fields[5].rstrip("\n")
            if loaded is not None and " ".join(fields[3:5]) == loaded:
                found.add(os.path.realpath(_LOADED["module"].__file__))
            elif not where.startswith("/memfd:") and os.path.basename(where).startswith("_sgpminer"):
                found.add(os.path.realpath(where))
    return sorted(found)


def _load_extension(name, path, fd):
    """Loads the extension module `name` from the file held by the descriptor `fd` (the sealed copy of the bytes that
    were hashed, _read_regular) through /proc/self/fd/<fd>, so the hashed bytes are the ones mapped and initialised.
    Fail closed: where that path does not lead to fd's file, ImportError before anything is initialised (never a load
    by `path`); then the mapping of that inode is confirmed in /proc/self/maps (ImportError), and __file__ and
    __spec__.origin are set to `path`. Registers the module in sys.modules only on success; returns
    (module, (st_dev, st_ino) of the file held by fd)."""
    held = os.fstat(fd)
    ident, by_fd = (held.st_dev, held.st_ino), "/proc/self/fd/%d" % fd
    try:
        reachable = os.path.samestat(os.stat(by_fd), held)
    except OSError:
        reachable = False
    if not reachable:
        raise ImportError("the held engine copy cannot be reached through /proc/self/fd; nothing was loaded")
    source = by_fd
    spec = importlib.util.spec_from_file_location(name, source, loader=importlib.machinery.ExtensionFileLoader(name, source))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        if not _mapped(ident):
            raise ImportError("the hashed file is not the one mapped")
    except BaseException:
        sys.modules.pop(name, None)
        raise
    module.__file__ = spec.origin = spec.loader.path = path
    return module, ident


def _load_selected_engine(root, environ=None):
    """For the launcher, the test runner and RUN_ME.sh, before `import sgpminer`: the selected file (bundled or
    SGP_MINER_ENGINE_DIR) is checked, then loaded with ExtensionFileLoader from the sealed copy of the bytes that were
    hashed (_load_extension) and registered as `sgpminer._sgpminer`, only in a process that has loaded no sgpminer module yet;
    on an error nothing is left registered. Returns its SHA-256. Raises _EngineFileError or _EngineLoadError."""
    hold = []
    try:
        try:
            path, sha256 = _engine_file(root, environ, hold)
        except (_EngineFileError, _EngineLoadError):
            raise
        except Exception:
            raise _EngineLoadError(LOAD_REFUSED) from None
        if any(n == "sgpminer" or n.startswith("sgpminer.") for n in sys.modules) or not hold:
            raise _EngineLoadError(LOAD_REFUSED)
        try:
            module, ident = _load_extension(MODULE, path, hold[0])
        except Exception:
            raise _EngineLoadError(LOAD_REFUSED) from None
        file = hold[0].file
    finally:
        for fd in hold:
            os.close(fd)
    _LOADED.clear()
    _LOADED.update(module=module, ident=ident, file=file, sha256=sha256)
    return sha256


def _real(path):
    return os.path.realpath(path) if isinstance(path, str) and path else None


def _check_loaded_engine(root, modules=None, environ=None):
    """Check the loaded engine (and that the loaded package is the selected folder's). For the engine loaded by
    _load_selected_engine: its recorded digest, after confirming that its loaded copy is still mapped and that its path
    still names the file that was hashed (otherwise CHANGED; the path is never hashed again). For a module loaded otherwise: the file found
    at its path, hashed. Returns {"sha256", "authorised_match"}; raises _EngineFileError."""
    modules = sys.modules if modules is None else modules
    chosen, _ = _select_engine_dir(root, environ)
    module = modules.get(MODULE)
    real = _real(getattr(module, "__file__", None)) if module is not None else None
    origin = _real(getattr(getattr(module, "__spec__", None), "origin", None))
    if real is None or origin != real:
        raise _EngineFileError(UNIDENTIFIED)
    for name, other in list(modules.items()):
        if other is not module and name.rsplit(".", 1)[-1] == "_sgpminer":
            raise _EngineFileError(SEVERAL)           # a second, distinct engine module, even for the same file
    base = os.path.realpath(chosen)                   # the boundary is the selected folder itself, resolved
    package = os.path.realpath(os.path.join(chosen, "sgpminer"))
    top = _real(getattr(modules.get("sgpminer"), "__file__", None))     # the loaded package's file, where it has one
    if not (real.startswith(base + os.sep) and real.startswith(package + os.sep)) or \
            top is not None and not top.startswith(package + os.sep):
        raise _EngineFileError(OUTSIDE)
    if _LOADED and _LOADED["module"] is module:
        try:
            named = os.lstat(real)
            if not _mapped(_LOADED["ident"]):
                raise ValueError("not mapped")
        except (OSError, ValueError):
            raise _EngineFileError(UNIDENTIFIED) from None
        if (named.st_dev, named.st_ino) != _LOADED["file"]:
            raise _EngineFileError(CHANGED)                      # the path now names another file than the one hashed
        sha256 = _LOADED["sha256"]
    else:
        try:
            sha256 = _read_regular(real)[0]
        except (OSError, ValueError):
            raise _EngineFileError(UNIDENTIFIED) from None
    expected = _expected_bundled(root)
    if base == os.path.realpath(_bundled_dir(root)) and expected != sha256:
        raise _EngineFileError(BUNDLED_MISMATCH)                # the bundled folder: only its expected digest
    return {"sha256": sha256, "authorised_match": MATCHED if expected == sha256 else NOT_MATCHED}


def _record_entry(checked, located_by, engine_version):
    """The run record's engine_artifact (version 7) from the check before mining. It never searches again."""
    return {"module_dir": RECORD_FOLDER_AND_FILE_NAME, "extension_file": RECORD_FOLDER_AND_FILE_NAME,
            "located_by": located_by, "engine_version": engine_version,
            "extension_sha256": checked["sha256"], "authorised_match": checked["authorised_match"]}


def _runner_start(root, modules=None, environ=None):
    """For the test runner, before it finds any test: (exit code, message, check result)."""
    try:
        return 0, None, _check_loaded_engine(root, modules, environ)
    except _EngineFileError as exc:
        return 2, "ENGINE ERROR\n  %s\n\nNo tests were run." % exc, None


def _runner_end(root, first, modules=None, environ=None):
    """For the test runner, after the tests: (exit code, message). A failed check or a different digest is exit 1."""
    try:
        again = _check_loaded_engine(root, modules, environ)
    except _EngineFileError as exc:
        return 1, "ENGINE ERROR\n  %s\n\nThe test result is not valid." % exc
    if first is None or again["sha256"] != first["sha256"]:
        return 1, "ENGINE ERROR\n  %s\n\nThe test result is not valid." % CHANGED
    return 0, None
