#!/usr/bin/env bash
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
# SGP-Miner v1.0 -- verify this package on this machine.
#
# One command, no arguments.
#
# It runs four MANDATORY checks and one measurement. VERIFIED is printed only if every
# mandatory check passes. The memory measurement is reported separately and does not by
# itself decide the verdict -- but the benchmark must RUN, because a benchmark that
# crashed is a failed check, not a missing number.
#
# The test check runs the DEFAULT test set of tests/run_tests.py, the only set it runs, always against the bundled
# engine. It is the set used after the qualification of version 1.0: the tests the developer ran in that qualification
# on the reference machine, plus the modules added after it (listed in tests/run_tests.py; see CHANGELOG).
#
# The full output is written to verification_output.log in a NEW folder made for this run with
# `mktemp -d` in $TMPDIR (or /tmp if TMPDIR is unset or empty). The script refuses, before any check:
# a package path (or a path it resolves to) that contains a newline or another control character; a TMPDIR that is not
# an absolute path to an existing folder or contains a control character; a TMPDIR inside the package folder (checked
# by its resolved path before anything is made, and the new folder checked again after it is made; the package folder
# must still be where it was); a log file that already exists or is a symbolic link; and any folder that cannot be
# resolved. A refusal after the new folder was made removes that folder if it is empty, or prints a `cleanup:` line.
# Paths are resolved without losing trailing characters. There is no setting for the log folder. Known limitation: the
# script checks the package folder it enters, not the script file the shell opened; do not replace the package folder
# (for example with a newer copy at the same path) while RUN_ME.sh is starting.
set -u
set -o noclobber                       # `>` never truncates an existing file
refuse() { printf '%s\n' "VERDICT: NOT VERIFIED  ($*)"; exit 2; }
drop_newdir() { rmdir -- "$NEWDIR" 2>/dev/null || { [ -n "${LOGDIR:-}" ] && rmdir -- "$LOGDIR" 2>/dev/null; } \
    || printf '%s\n' "cleanup: the new log folder was NOT removed: $NEWDIR${LOGDIR:+ (resolved: $LOGDIR)}; remove it by hand"; }
has_ctrl() { local LC_ALL=C; case "$1" in *[[:cntrl:]]*|*[$'\001'-$'\037'$'\177']*) return 0 ;; esac; return 1; }
# A command substitution drops trailing newlines; each one below appends "." and removes it, so nothing is lost.
has_ctrl "$0" && refuse "the path of this script contains a newline or another control character; move the package to a plain folder name"
SELF="$(readlink -f -- "$0" && echo .)" || refuse "cannot resolve the path of this script"
SELF="${SELF%.}"; SELF="${SELF%$'\n'}"
[ -n "$SELF" ] || refuse "cannot resolve the path of this script"
has_ctrl "$SELF" && refuse "the package path contains a newline or another control character; move the package to a plain folder name"
PKG="$(dirname -- "$SELF" && echo .)" || refuse "cannot resolve the package folder"
PKG="${PKG%.}"; PKG="${PKG%$'\n'}"
[ -n "$PKG" ] || refuse "cannot resolve the package folder"
cd -- "$PKG" || refuse "cannot enter the package folder"
PKG="$(pwd -P && echo .)" || refuse "cannot resolve the package folder"
PKG="${PKG%.}"; PKG="${PKG%$'\n'}"
[ -n "$PKG" ] && [ "${PKG#/}" != "$PKG" ] || refuse "cannot resolve the package folder"
has_ctrl "$PKG" && refuse "the package path contains a newline or another control character; move the package to a plain folder name"
[ "$PKG" -ef . ] && [ -f "$PKG/RUN_ME.sh" ] || refuse "cannot resolve the package folder"
BASE="${TMPDIR:-/tmp}"
case "$BASE" in /*) ;; *) refuse "TMPDIR must be an absolute path (it is '$BASE')" ;; esac
has_ctrl "$BASE" && refuse "TMPDIR contains a newline or another control character"
# The base is resolved physically (cd -P: a symbolic link is followed before "..") BEFORE anything is made, refused if
# it is the package folder or inside it, and the new log folder is made under that resolved path.
BASEREAL="$(cd -P -- "$BASE" && pwd -P && echo .)" \
    || refuse "TMPDIR must be an absolute path to an existing folder (it is '$BASE')"
BASEREAL="${BASEREAL%.}"; BASEREAL="${BASEREAL%$'\n'}"
[ -n "$BASEREAL" ] && [ "${BASEREAL#/}" != "$BASEREAL" ] && ! has_ctrl "$BASEREAL" \
    || refuse "cannot resolve the folder TMPDIR names ($BASE)"
case "$BASEREAL/" in
    "$PKG"/*) refuse "the log folder would be inside the package folder: set TMPDIR to a folder outside $PKG" ;;
esac
NEWDIR="$(mktemp -d -- "$BASEREAL/sgp-miner-verify.XXXXXX" && echo .)" \
    || refuse "cannot make a new folder for the log in $BASE (set TMPDIR to a folder you can write to)"
NEWDIR="${NEWDIR%.}"; NEWDIR="${NEWDIR%$'\n'}"
[ -n "$NEWDIR" ] && [ "${NEWDIR#/}" != "$NEWDIR" ] && ! has_ctrl "$NEWDIR" \
    || refuse "cannot make a new folder for the log in $BASE (set TMPDIR to a folder you can write to)"
LOGDIR="$(cd -P -- "$NEWDIR" && pwd -P && echo .)" || { drop_newdir; refuse "cannot resolve the new log folder $NEWDIR"; }
LOGDIR="${LOGDIR%.}"; LOGDIR="${LOGDIR%$'\n'}"
[ -n "$LOGDIR" ] && [ "${LOGDIR#/}" != "$LOGDIR" ] && ! has_ctrl "$LOGDIR" || { drop_newdir; refuse "cannot resolve the new log folder $NEWDIR"; }
# Checked again AFTER the folder is made: the package folder must still be the one this script is running in, at the
# same path, and the new folder must not be inside it (by its resolved path or by the package's current path).
NOW="$(pwd -P && echo .)" || { drop_newdir; refuse "cannot resolve the package folder"; }
NOW="${NOW%.}"; NOW="${NOW%$'\n'}"
if [ "$NOW" != "$PKG" ] || ! [ "$PKG" -ef . ]; then
    drop_newdir; refuse "the package folder moved while this script was starting; run it again"
fi
case "$LOGDIR/" in
    "$PKG"/*) drop_newdir
              refuse "the log folder would be inside the package folder: set TMPDIR to a folder outside $PKG" ;;
esac
LOG="$LOGDIR/verification_output.log"
if [ -e "$LOG" ] || [ -L "$LOG" ]; then drop_newdir; refuse "$LOG already exists; it is not overwritten"; fi
{ : > "$LOG"; } 2>/dev/null || { drop_newdir; refuse "cannot create $LOG"; }
if [ -L "$LOG" ] || [ ! -f "$LOG" ] || [ -s "$LOG" ]; then drop_newdir; refuse "$LOG is not a new empty file"; fi
echo "Log: $LOG"
say() { printf '%s\n' "$*" | tee -a "$LOG"; }

FAILED=""
note_fail() { FAILED="${FAILED}${FAILED:+, }$1"; }

say "SGP-Miner v1.0 -- Scientific standalone edition, RAM-optimized"
say "$(date -u '+%Y-%m-%d %H:%M:%S UTC')  on  $(uname -sr)"
say ""

# ---- MANDATORY 1: interpreter -------------------------------------------------------
PY=""
for c in python3.12 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)' 2>/dev/null; then
        PY="$(command -v "$c")"; break
    fi
done
if [ -z "$PY" ]; then
    say "[1/4] interpreter          FAILED"
    say "      The prebuilt engine is built for CPython 3.12 and needs exactly that."
    say "      Found: $(python3 -V 2>&1)"
    say "      Install CPython 3.12, or rebuild the engine from engine/source (INSTALL.md)."
    say ""
    say "VERDICT: NOT VERIFIED  (no CPython 3.12 on this machine)"
    exit 2
fi
say "[1/4] interpreter          OK   $PY ($("$PY" -V 2>&1))"

# ---- MANDATORY 2: the engine imports ------------------------------------------------
# First, before the engine is imported, the bundled engine file is checked and loaded as bin/sgp-miner does it (the one
# file named in engine/BUNDLED_ENGINE.sha256, its SHA-256 against that file, then loaded by its path), so a damaged or
# changed engine file is refused here and never loaded.
if ! "$PY" -I -B -c "import os, sys; sys.path.insert(0, 'lib'); import engine_file_check as K
try: K._load_selected_engine(os.getcwd(), {})
except K._EngineFileError as exc: sys.exit('ENGINE ERROR: %s' % exc)
except K._EngineLoadError: sys.exit('ENGINE ERROR: %s' % K.LOAD_REFUSED)" 2>>"$LOG"; then
    say "[2/4] engine import        FAILED  -- the engine file was refused or could not be loaded; see $LOG"
    note_fail "engine file check"
    say ""
    say "VERDICT: NOT VERIFIED  (the engine file was refused or could not be loaded; nothing further can be checked)"
    exit 2
fi
EV="$("$PY" -I -B -c "import os, sys; sys.path.insert(0, 'lib'); import engine_file_check as K
try: K._load_selected_engine(os.getcwd(), {}); sys.path.insert(0, 'engine/prebuilt'); import sgpminer
except K._EngineFileError as exc: sys.exit('ENGINE ERROR: %s' % exc)
except K._EngineLoadError: sys.exit('ENGINE ERROR: %s' % K.LOAD_REFUSED)
print(sgpminer.ENGINE_VERSION)" 2>>"$LOG")"
if [ -z "$EV" ]; then
    say "[2/4] engine import        FAILED  -- see $LOG"
    note_fail "engine import"
    say ""
    say "VERDICT: NOT VERIFIED  (the engine did not import; nothing further can be checked)"
    exit 2
fi
say "[2/4] engine import        OK   $EV"

# ---- MANDATORY 3: file integrity ----------------------------------------------------
if [ -f PACKAGE_MANIFEST.sha256 ]; then
    if sha256sum -c --quiet PACKAGE_MANIFEST.sha256 >>"$LOG" 2>&1; then
        say "[3/4] file integrity       OK   $(wc -l < PACKAGE_MANIFEST.sha256) files match the manifest"
    else
        say "[3/4] file integrity       FAILED  -- files differ from the manifest:"
        sha256sum -c PACKAGE_MANIFEST.sha256 2>/dev/null | grep -v ': OK$' | head -10 | sed 's/^/        /' | tee -a "$LOG"
        note_fail "file integrity"
    fi
else
    say "[3/4] file integrity       FAILED  -- PACKAGE_MANIFEST.sha256 is missing"
    note_fail "file integrity (manifest absent)"
fi

# ---- MANDATORY 4: the test suite ----------------------------------------------------
if SGP_MINER_ALL_TESTS= SGP_MINER_ENGINE_DIR= "$PY" -I tests/run_tests.py >>"$LOG" 2>&1; then
    say "[4/4] test suite           OK   $(grep -oE '^Ran [0-9]+ tests' "$LOG" | tail -1 | grep -oE '[0-9]+') tests of the default set, including byte equality of the two result writers with both sets of mining settings"
    grep -E '^cleanup: ' "$LOG" | tail -1 | sed 's/^/      /' | tee -a /dev/null
else
    say "[4/4] test suite           FAILED"
    grep -E "^(FAIL|ERROR):" "$LOG" | head -15 | sed 's/^/        /' | tee -a "$LOG"
    grep -E "^Ran [0-9]+ tests|^FAILED" "$LOG" | tail -2 | sed 's/^/        /' | tee -a "$LOG"
    grep -E '^cleanup: ' "$LOG" | tail -1 | sed 's/^/        /' | tee -a /dev/null
    note_fail "test suite"
fi
say ""

# ---- MEASUREMENT: memory, reported separately ---------------------------------------
say "---- memory measurement (reported, not a pass/fail threshold) ----"
if SGP_PKG="$PWD" STREAM_DIR="$PWD/lib" \
   "$PY" -I -B tests/ram_benchmark.py tests/data/ram/synthetic_ram.json 4000 >>"$LOG" 2>&1; then
    sed -n '/^  corpus /,/^  total peak/p' "$LOG" | tail -14 | tee -a /dev/null
    say ""
    say "benchmark                  OK   (the figures above are from THIS machine)"
    say "Note: the percentage reduction depends on the workload. The serializer's own"
    say "      memory cost is largely removed; total peak falls by less, because holding"
    say "      the result and the graphs in memory is unaffected by this change."
else
    say "benchmark                  FAILED  -- the measurement did not complete; see $LOG"
    note_fail "memory benchmark"
fi
say ""

# ---- verdict ------------------------------------------------------------------------
if [ -z "$FAILED" ]; then
    say "VERDICT: VERIFIED  -- all 4 mandatory checks passed and the benchmark completed."
    say "         Full output in $LOG."
    exit 0
fi
say "VERDICT: NOT VERIFIED  -- failed: $FAILED"
say "         Do not use this package for scientific work until it verifies."
say "         Full output in $LOG. Send that file rather than adjusting anything."
exit 1
