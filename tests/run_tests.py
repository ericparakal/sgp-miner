#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Run the package's unit tests against the engine the commands would use (bundled, or SGP_MINER_ENGINE_DIR).

By default it runs the DEFAULT SET: the test modules and single tests listed below. It is the set used after the
qualification of version 1.0: the tests the developer ran in that qualification on the reference machine, plus the
modules added after it (`test_streaming_occurrence_positions` in rc17; `test_runner_base_checks`, `test_save_contract_matrix`
and `test_save_contract_matrix_valid` in rc19; `test_single_reader_checks` after rc19; `test_derived_value_rules` and
`test_recheck_rules` in rc22; `test_save_simplification_checks` in rc23; `test_required_members` and
`test_save_regressions` in rc24; `test_v11_a1_mine_settings_refusals`, `test_v11_a2_mine_cap_boundary` and
`test_v11_a3_save_range_refusals` after rc24; `test_targeted_corrections` in rc24 v1.2; `test_v13_corrections` and
`test_v13_native` in rc24 v1.3; `test_v14_corrections` and `test_v14_native` in rc24 v1.4; `test_v15_corrections`
in rc24 v1.5; see CHANGELOG).
`tests/ram_peak_check.py` (memory of the save routes) is held: it is not a test module and no script runs it.
It runs no other test. `--list` prints the tests of the set without running them. The tests' temporary files go to one
private folder that this script makes in TMPDIR (or /tmp) and removes; any entry it cannot remove is reported. TMPDIR
must be an absolute path to an existing folder outside the package folder; otherwise the run is refused before anything
is created.
Usage: run_tests.py [--list]"""
import os
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True      # the package directory stays exactly as shipped

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# The default set: whole modules (every test in them) ...
DEFAULT_MODULES = (
    "test_api_and_entry",
    "test_boundary_more",
    "test_boundary_refusals",
    "test_boundary_universes",
    "test_check2_regression",
    "test_cli_object_id_and_regime",
    "test_cli_output_v3",
    "test_command_checks",
    "test_command_frequent_export",
    "test_command_more",
    "test_concept_set_size_checks",
    "test_containment_checks",
    "test_contract_lower_bounds",
    "test_derived_value_rules",
    "test_docs_limitations",
    "test_docs_more",
    "test_docs_statements",
    "test_duplicate_universe_checks",
    "test_effective_config_record",
    "test_effective_regime_record",
    "test_empty_selection_checks",
    "test_engine_file_check",
    "test_exact_names",
    "test_fca_load_checks",
    # test_fixture_isolation is held (tests/_selection.py HELD_MODULES): it re-runs whole modules in a child, outside
    # this runner's selection and timeout, so a selection by test IDs cannot see what it runs
    "test_full_lattice_prefix",
    "test_golden_list_checks",
    "test_group_mining_checks",
    "test_gz_save_limit",
    "test_input_contract",
    "test_input_endings_checks",
    "test_input_limits",
    "test_interchange_1x",
    "test_json_reader",
    "test_load_result_checks",
    "test_mine_checks",
    "test_native_controls",
    "test_native_more",
    "test_native_occurrences",
    "test_native_rebind",
    "test_native_save",
    "test_native_universes",
    "test_new_output_folder",
    "test_output_folder_checks",
    "test_pattern_id_checks",
    "test_private_copy_cleanup",
    "test_python_boundary",
    "test_rc25_fix1_sites",
    "test_rc25_rows",
    "test_rc25_passb",
    "test_rc25_passc",
    "test_rc25_passd",
    "test_rc25_passe",
    "test_rc25_passf",
    "test_rc25_passg",
    "test_rc25_passh",
    "test_rc25_passj",
    "test_rc25_passl",
    "test_rc25_passl2",
    "test_rc25_passm",
    "test_rc25_passn",
    "test_rc25_passq",
    "test_rc25_passr",
    "test_rc25_passs",
    "test_rc25_passt",
    "test_rc25_passv",
    "test_rc25_passw",
    "test_rc25_passy",
    "test_rc25_passz",
    "test_rc25_threefixes",
    "test_rc25_interface",
    "test_rc25_load",
    "test_rc25_loadsplit",
    "test_rc25_publish",
    "test_rc25_rules",
    "test_rc25_streaming_publication",
    "test_rc25_native_qualification",
    "test_rc25_fca_qualification",
    "test_ram_cli_integration",
    "test_rebind_checks",
    "test_recheck_rules",
    "test_required_members",
    "test_run_record_checks",
    "test_runner_base_checks",
    "test_save_contract_matrix",
    "test_save_contract_matrix_valid",
    "test_save_regressions",
    "test_save_simplification_checks",
    "test_setting_spellings",
    "test_settings_read_checks",
    "test_settings_snapshot",
    "test_single_reader_checks",
    "test_shipped_engine_files",
    "test_staging_checks",
    "test_streaming_occurrence_positions",
    "test_support_resolver",
    "test_targeted_corrections",
    "test_tve_read_checks",
    "test_two_input_refusals",
    "test_v11_a1_mine_settings_refusals",
    "test_v11_a2_mine_cap_boundary",
    "test_v11_a3_save_range_refusals",
    "test_v13_corrections",
    "test_v13_native",
    "test_v14_corrections",
    "test_v14_native",
    "test_v15_corrections",
    "test_writer_copy_checks",
    "test_writer_mapping_checks",
    "test_writer_refusal_checks",
    "test_writer_run_checks",
    "test_writer_snapshot_checks",
)
# ... and single tests of modules that are not run whole by default.
DEFAULT_TESTS = (
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_a_partial_object_id_set_is_refused",
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_alternative_settings_apply_all_three_conventions",
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_alternative_settings_are_byte_identical",
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_alternative_settings_at_a_low_pattern_cap",
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_alternative_support_universe_is_recorded_in_the_universe_block",
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_an_active_pattern_cap_against_the_reference",
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_single_vertex_present_in_scientific_absent_in_alternative",
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_supplied_object_identifiers",
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_supplied_object_identifiers_with_non_ascii",
    "test_modes_and_identity.ModeAndIdentityEquivalence.test_supplied_object_identifiers_with_the_alternative_settings",
    "test_public_api_serializer.PublicApiSerializer.test_api_and_cli_agree",
    "test_public_api_serializer.PublicApiSerializer.test_api_output_matches_the_engine_serializer",
    "test_public_api_serializer.PublicApiSerializer.test_api_output_matches_with_supplied_object_identifiers",
    "test_public_api_serializer.PublicApiSerializer.test_api_uses_the_streaming_serializer_by_default",
    "test_public_api_serializer.PublicApiSerializer.test_api_version_advertises_mining_and_saving",
    "test_writer_settings_agreement.EveryEntryPoint.test_a_setting_name_must_be_an_ordinary_string",
    "test_writer_settings_agreement.WholeOutputs.test_the_memory_saving_writer_agrees_with_the_engine_writer_for_every_setting",
)

USAGE = "usage: run_tests.py [--list]"
ARGS = sys.argv[1:]
if "--all" in ARGS:
    print("run_tests.py: --all is not available in version 1.0.0; only the default set is run (docs/MANUAL.md, section 1).",
          file=sys.stderr)
    raise SystemExit(2)
if any(a != "--list" for a in ARGS):
    print(USAGE, file=sys.stderr)
    raise SystemExit(2)
LIST_ONLY = "--list" in ARGS

sys.path.insert(0, os.path.join(ROOT, "lib"))
import engine_file_check  # noqa: E402

engine_dir, located = engine_file_check._select_engine_dir(ROOT)
NOT_IMPORTED = "ENGINE ERROR\n  %s\n\nNo tests were run." % engine_file_check.LOAD_REFUSED
try:                                                               # before `import sgpminer` (same as the command)
    engine_file_check._load_selected_engine(ROOT)
except engine_file_check._EngineFileError as exc:
    print("ENGINE ERROR\n  %s\n\nNo tests were run." % exc, file=sys.stderr)
    raise SystemExit(2)
except engine_file_check._EngineLoadError:                         # the one fixed refusal, exit 2
    print(NOT_IMPORTED, file=sys.stderr)
    raise SystemExit(2)
sys.path[:0] = [HERE, engine_dir]
from _selection import PROHIBITED_MODULES, PROHIBITED_TESTS, HELD_MODULES, Refused, admit  # noqa: E402  (one rule)
try:
    import sgpminer  # noqa: E402
except Exception:                                                  # fixed text, exit 2, before any test is found
    print(NOT_IMPORTED, file=sys.stderr)
    raise SystemExit(2)
code, message, first = engine_file_check._runner_start(ROOT)      # before any test is found
if code:
    print(message, file=sys.stderr)
    raise SystemExit(code)
print(f"engine: {sgpminer.ENGINE_VERSION} ({located}; {first['authorised_match']})")
NAMES = DEFAULT_MODULES + DEFAULT_TESTS
if any(n.split(".")[0] in PROHIBITED_MODULES + HELD_MODULES for n in NAMES):          # never expected; refuses before any test is found
    print("run_tests.py: the default set names a test that must not run; no tests were run.", file=sys.stderr)
    raise SystemExit(2)


def _scratch_base(env):
    """The folder in which the runner makes its own folder: TMPDIR, or /tmp if it is unset or empty (as RUN_ME.sh),
    resolved once to its physical path (links and '..' are resolved by the file system, not by spelling). That one path
    is used for the containment check, for making the folder and for the check after it is made. Returns None if the
    value is not an absolute path to an existing folder. Nothing is created."""
    base = env.get("TMPDIR") or "/tmp"
    if not os.path.isabs(base):
        return None
    try:
        base = os.path.realpath(base, strict=True)   # every part must exist ('missing/..' is refused, as `cd` refuses it)
    except (OSError, ValueError):
        return None
    return base if os.path.isdir(base) else None


def _package_dirs(root):
    """The identities (st_dev, st_ino) of the package folder and of every folder inside it, found without following
    links. Read before anything is created. A folder that cannot be read raises OSError (the run is then refused)."""
    def fail(exc):
        raise exc
    keys = set()
    for top, _dirs, _files in os.walk(root, onerror=fail, followlinks=False):
        st = os.stat(top)
        keys.add((st.st_dev, st.st_ino))
    return keys


def _inside_package(path, root, package_dirs):
    """True if `path` is the package folder or inside it: by its resolved path, or because the path or one of its
    ancestors is one of the package's folders by identity (an alias, another spelling, or a second mount of a package
    folder on the same device). A path that cannot be checked counts as inside (refused)."""
    real, root = os.path.realpath(path), os.path.realpath(root)
    if real == root or real.startswith(root + os.sep):
        return True
    try:
        while True:                                  # any ancestor that IS a package folder (alias, case, bind mount)
            st = os.stat(real)
            if (st.st_dev, st.st_ino) in package_dirs:
                return True
            parent = os.path.dirname(real)
            if parent == real:
                return False
            real = parent
    except OSError:
        return True                                  # cannot be checked: refused


def _make_scratch(base):
    """Makes the runner's OWN folder in `base` (the path from _scratch_base) and returns its path. dir= is given, so
    tempfile never probes another candidate; the folder made is the folder checked and the folder removed."""
    return tempfile.mkdtemp(prefix="sgp-miner-tests.", dir=base)


def _made_in(scratch, base):
    """True if the folder made is an entry of `base` itself (its parent has the identity of `base`)."""
    try:
        return os.path.samestat(os.stat(os.path.dirname(scratch)), os.stat(base))
    except OSError:
        return False


BASE = _scratch_base(os.environ)                     # nothing is created before these checks
if BASE is None:
    print("run_tests.py: TMPDIR must be an absolute path to an existing folder; no tests were run.", file=sys.stderr)
    raise SystemExit(2)
try:
    PACKAGE_DIRS = _package_dirs(ROOT)
except OSError:
    print("run_tests.py: the package folder could not be read to check TMPDIR; no tests were run.", file=sys.stderr)
    raise SystemExit(2)
if _inside_package(BASE, ROOT, PACKAGE_DIRS):
    print("run_tests.py: TMPDIR is inside the package folder; set it to a folder outside; no tests were run.", file=sys.stderr)
    raise SystemExit(2)
SCRATCH = _make_scratch(BASE)
CLEANUP_FAILURES = []
CLEANUP_DONE = []


def _note(function, path, exc_info):
    CLEANUP_FAILURES.append(path)


def _cleanup():
    """Removes the runner's own folder once and always prints one `cleanup:` line. The count is of the removals that
    failed (shutil.rmtree's error callbacks; entries inside a folder that could not be listed are not counted
    separately); `folder left` says whether the folder itself still exists afterwards."""
    if CLEANUP_DONE:
        return
    CLEANUP_DONE.append(True)
    if os.path.islink(SCRATCH) or not os.path.isdir(SCRATCH):
        reason = "it is a link" if os.path.islink(SCRATCH) else ("it is gone" if not os.path.lexists(SCRATCH) else
                                                                  "it is not a folder")
        print(f"cleanup: not attempted ({reason}): {SCRATCH}", file=sys.stderr)
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(SCRATCH, onexc=lambda f, p, e: _note(f, p, e))
    else:
        shutil.rmtree(SCRATCH, onerror=_note)
    left = os.path.lexists(SCRATCH)
    print(f"cleanup: {len(CLEANUP_FAILURES)} failures; folder left: {'yes' if left else 'no'}"
          + ("" if not CLEANUP_FAILURES else f" (failed removals: " + ", ".join(CLEANUP_FAILURES[:5]) + ")"),
          file=sys.stderr if CLEANUP_FAILURES or left else sys.stdout)


import atexit
atexit.register(_cleanup)                       # also after an early exit; a second call does nothing harmful
if not _made_in(SCRATCH, BASE):                 # refused through the ordinary cleanup: one `cleanup:` line, exit code 2
    print("run_tests.py: the temporary folder was not made in the checked TMPDIR folder; no tests were run.", file=sys.stderr)
    raise SystemExit(2)
if _inside_package(SCRATCH, ROOT, PACKAGE_DIRS):  # the same: one `cleanup:` line, exit code 2
    print("run_tests.py: the temporary folder resolved inside the package folder; no tests were run.", file=sys.stderr)
    raise SystemExit(2)
os.environ["TMPDIR"] = tempfile.tempdir = SCRATCH   # children inherit TMPDIR (-I does not ignore it)


def test_ids(s):
    for t in s:
        yield from (test_ids(t) if isinstance(t, unittest.TestSuite) else [t.id()])


try:                                                               # the one selection rule (tests/_selection.py)
    suite = admit(unittest.defaultTestLoader.loadTestsFromNames(NAMES))
except Refused:
    suite = None
if suite is None or set(test_ids(suite)) & set(PROHIBITED_TESTS):  # never expected; refuses before any test runs
    print("run_tests.py: the default set names a test that must not run; no tests were run.", file=sys.stderr)
    raise SystemExit(2)
label = "DEFAULT (%d whole modules and %d single tests)" % (len(DEFAULT_MODULES), len(DEFAULT_TESTS))


print(f"test set: {label}; tests in this set: {suite.countTestCases()}")
if LIST_ONLY:
    for name in test_ids(suite):
        print(name)
    result = None
else:
    result = unittest.TextTestRunner(verbosity=1).run(suite)
code, message = engine_file_check._runner_end(ROOT, first)
if code:
    print(message, file=sys.stderr)
    raise SystemExit(code)
_cleanup(); atexit.unregister(_cleanup)
print(f"test set: {label}; tests in this set: {suite.countTestCases()}")
raise SystemExit(0 if result is None or result.wasSuccessful() else 1)
