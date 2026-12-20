# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""A runner may load the real engine before the stand-in test modules run (tests/run_tests.py does). The stand-in modules
must then still pass and leave the loaded `sgpminer` modules and sys.path exactly as they found them, so later tests and
the runner's final engine check still see the loaded engine. Shown in a child process, with module objects standing in
for a loaded engine (no compiled engine is loaded here; tests/test_native_controls.py repeats it with the real engine).
On a platform other than Linux the child reports that platform, and the stand-in modules' Linux-only checks are skipped
with a reason that begins "Linux only"; those skips are expected there, and nothing may open /proc/self/maps or
/dev/full."""
import json, os, subprocess, sys, unittest

LINUX = sys.platform.startswith("linux")

HERE = os.path.dirname(os.path.abspath(__file__))
MODULES = ["test_private_copy_cleanup", "test_tve_read_checks", "test_python_boundary", "test_gz_save_limit",
           "test_two_input_refusals", "test_input_contract", "test_contract_lower_bounds", "test_full_lattice_prefix",
           "test_load_result_checks", "test_input_limits", "test_boundary_refusals"]
CHILD = r'''
import json, os, sys, types, unittest
sys.dont_write_bytecode = True
sys.platform = %(platform)r          # the platform of the test that started this child (unchanged on a real system)
if not sys.platform.startswith("linux"):
    def _hook(event, args):
        if event == "open" and isinstance(args[0], str) and args[0] in ("/proc/self/maps", "/dev/full"):
            raise RuntimeError("opened " + args[0])
    sys.addaudithook(_hook)
sys.path.insert(0, %(here)r)
pkg, eng = types.ModuleType("sgpminer"), types.ModuleType("sgpminer._sgpminer")
eng.__file__ = "/loaded/elsewhere/_sgpminer.cpython-312-x86_64-linux-gnu.so"
sys.modules["sgpminer"], sys.modules["sgpminer._sgpminer"] = pkg, eng
out = {}
for name in %(modules)r:
    from _selection import admit
    suite = unittest.defaultTestLoader.loadTestsFromName(name)        # importing a module may add its own folder
    suite = admit(suite)
    path = list(sys.path)
    r = unittest.TextTestRunner(stream=open(os.devnull, "w"), verbosity=0).run(suite)
    left = sorted(k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer."))
    out[name] = {"run": r.testsRun, "ok": r.wasSuccessful(), "skipped": len(r.skipped),
                 "reasons": sorted({reason for _, reason in r.skipped}),
                 "kept": sys.modules.get("sgpminer") is pkg and sys.modules.get("sgpminer._sgpminer") is eng
                         and left == ["sgpminer", "sgpminer._sgpminer"],
                 "path": sys.path == path}
print(json.dumps(out))
'''


class StandInModulesLeaveALoadedEngineInPlace(unittest.TestCase):
    def test_every_stand_in_module(self):
        p = subprocess.run([sys.executable, "-I", "-B", "-c", CHILD % {"here": HERE, "modules": MODULES, "platform": sys.platform}],
                           capture_output=True, text=True, timeout=600,
                           env=dict({"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},   # the runner's TMPDIR, if set
                                    **({"TMPDIR": os.environ["TMPDIR"]} if os.environ.get("TMPDIR") else {})))
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        out = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(sorted(out), sorted(MODULES))
        for name in MODULES:
            with self.subTest(module=name):
                r = out[name]
                self.assertTrue(r["kept"], "the pre-loaded sgpminer module was lost")
                self.assertTrue(r["path"], "sys.path was not restored")
                self.assertTrue(r["ok"] and r["run"] > 0, "the module did not pass: %r" % (r,))
                if LINUX:
                    self.assertEqual(r["skipped"], 0, "a test was skipped on Linux: %r" % (r,))
                else:                                      # elsewhere only the Linux-only checks may be skipped
                    self.assertTrue(all(x.startswith("Linux only") for x in r["reasons"]), "an unexpected skip: %r" % (r,))


if __name__ == "__main__":
    unittest.main()
