# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The one selection rule of the package's tests: tests/run_tests.py and every test that loads other tests (in its own
process or in a child) load them only through admit(), so no loader reaches a test that must never run.

PROHIBITED_MODULES: modules that must never run (they pass a literal 0 or -1 pattern cap, or compare such runs).
PROHIBITED_TESTS: single tests that must never run, even inside a module loaded whole.
HELD_MODULES: modules kept in the package but not in the default set, run only when named on purpose:
`test_fixture_isolation` re-runs whole modules in a child process, outside the runner's selection and timeout, so a
selection made by test IDs cannot see what that child runs."""
import unittest

PROHIBITED_MODULES = ("test_zero_pattern_cap", "test_zero_cap_stand_in", "test_spelling_parity", "test_effective_config")
PROHIBITED_TESTS = ("test_rebind_checks.Ranges.test_counts_inside_the_range_reach_the_engine",
                    "test_rebind_checks.Ranges.test_counts_outside_the_engine_range_are_refused")
HELD_MODULES = ("test_fixture_isolation",)


class Refused(Exception):
    """A loaded suite holds a test of a prohibited module; nothing of it may run."""


def _ids(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from _ids(t)
        else:
            yield t.id()


def _without(suite, names):
    out = unittest.TestSuite()
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            out.addTest(_without(t, names))
        elif t.id() not in names:
            out.addTest(t)
    return out


def admit(suite):
    """The suite without PROHIBITED_TESTS (each test kept in its own module's order); Refused if any test in it belongs
    to a PROHIBITED_MODULE."""
    if any(i.split(".")[0] in PROHIBITED_MODULES for i in _ids(suite)):
        raise Refused("a loaded test belongs to a module that must never run; nothing was run")
    out = _without(suite, set(PROHIBITED_TESTS))
    if set(_ids(out)) & set(PROHIBITED_TESTS):
        raise Refused("a loaded test must never run; nothing was run")
    return out
