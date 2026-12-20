#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""stablegraph_run reports a failure to open, write or close each of its output files.

For --out, --patterns and --stats: (a) a path in a folder that does not exist (cannot be opened), (b) /dev/full with a
small output (the failure appears only when the file is closed), (c) /dev/full with a larger output (the failure appears
while writing; --stats has no large case). Each must give exit code 1, exactly "cannot write PATH" on stderr and nothing
on stdout. Cases (b) and (c) are skipped where /dev/full does not exist; the check then exits with 77 (registered as
CTest's skip code), never 0, because the write and close checks were not exercised. It does not tell whether a failure
was found by the write-error check or by the close check, and has no write-phase case for --stats (see the source).

Usage: output_error_check.py STABLEGRAPH_RUN"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SMALL = "t # 0\nv 0 0\nv 1 1\ne 0 1 0\nt # 1\nv 0 0\nv 1 1\ne 0 1 0\nt # 2\nv 0 0\n"


def main(argv):
    runner = argv[1]
    problems, ran, skipped = [], 0, 0
    with tempfile.TemporaryDirectory() as tmp:
        small = os.path.join(tmp, "small.tve")
        with open(small, "w") as fh:
            fh.write(SMALL)
        small_args = ["--in", small, "--minsup", "2", "--thld", "0"]
        large_args = ["--in", os.path.join(HERE, "data", "synth_300.txt"), "--objects", "299", "--minsup", "20",
                      "--occurrences"]
        for option in ("--out", "--patterns", "--stats"):
            for kind, base, target in (("unopenable", small_args, os.path.join(tmp, "no_such_folder", "x.json")),
                                       ("close", small_args, "/dev/full"), ("write", large_args, "/dev/full")):
                if kind == "write" and option == "--stats":
                    continue
                if target == "/dev/full" and not os.path.exists("/dev/full"):
                    skipped += 1
                    continue
                case = os.path.join(tmp, option[2:] + "_" + kind)
                os.mkdir(case)
                files = {"--out": os.path.join(case, "r.json"), "--patterns": os.path.join(case, "p.json"),
                         "--stats": os.path.join(case, "s.json")}
                files[option] = target
                cmd = [runner] + base + [x for k, v in files.items() for x in (k, v)]
                r = subprocess.run(cmd, capture_output=True, text=True, cwd=case)
                ran += 1
                if r.returncode != 1 or r.stderr != "cannot write %s\n" % target or r.stdout != "":
                    problems.append(f"{option} {kind}: exit {r.returncode}, stderr {r.stderr[-120:]!r}")
    for p in problems:
        print("FAIL " + p)
    print(f"{'FAIL' if problems else 'PASS' if not skipped else 'INCOMPLETE'} output_error_check: {ran} cases run, "
          f"{len(problems)} failed, {skipped} skipped")
    return 1 if problems or not ran else 77 if skipped else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
