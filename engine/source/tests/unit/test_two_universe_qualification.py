#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""StableGraph Engine — two-universe schema check.

This is NOT the production configuration loader. It is a minimal
check proving
that the schema stub's SHAPE keeps physical_transaction_count
and scientific_universe.object_count as two independent fields — i.e.
the infrastructure does not force physical input size to equal the
scientific universe size, which is required because the last transaction
must remain physically present in the input file while being excluded
from the scientific universe.

Contains no frequent-subgraph-mining logic.
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
SCHEMA_STUB = HERE.parent.parent / "config" / "two_universe_schema_stub.json"


def main() -> int:
    with open(SCHEMA_STUB) as f:
        cfg = json.load(f)

    physical_count = cfg["physical_input"]["physical_transaction_count"]
    physical_range = cfg["physical_input"]["physical_id_range"]
    scientific_count = cfg["scientific_universe"]["object_count"]
    scientific_range = cfg["scientific_universe"]["scientific_id_range"]

    ok = True

    if physical_count != 200:
        print(f"STOP: physical_transaction_count expected 200, got {physical_count}")
        ok = False
    if scientific_count != 199:
        print(f"STOP: scientific_universe.object_count expected 199, got {scientific_count}")
        ok = False

    # The relation itself: N graphs, N-1 designated objects.
    if scientific_count != physical_count - 1:
        print(f"STOP: expected N graphs and N-1 objects, got {physical_count} and {scientific_count}")
        ok = False

    # The key check: these two counts are DIFFERENT, and the schema
    # shape does not contain, and must not contain, any rule forcing them
    # to be equal.
    if physical_count == scientific_count:
        print("STOP: physical_transaction_count and scientific_universe.object_count "
              "are equal — this would silently hide the two-universe distinction "
              "this check exists to prove is representable.")
        ok = False
    else:
        print(f"OK: physical_transaction_count ({physical_count}) != "
              f"scientific_universe.object_count ({scientific_count}) — "
              f"the schema shape keeps these independent, as required.")

    # Transaction 199 must be physically present but scientifically excluded.
    excluded_id = physical_range[1]  # 199
    if excluded_id in range(scientific_range[0], scientific_range[1] + 1):
        print(f"STOP: transaction id {excluded_id} is physically present but was "
              f"NOT excluded from the scientific range {scientific_range}.")
        ok = False
    else:
        print(f"OK: transaction id {excluded_id} remains physically present "
              f"(physical range {physical_range}) while excluded from the "
              f"scientific range {scientific_range}.")

    # The scientific range must contain exactly object_count entries.
    scientific_span = scientific_range[1] - scientific_range[0] + 1
    if scientific_span != scientific_count:
        print(f"STOP: scientific_id_range {scientific_range} spans {scientific_span} "
              f"ids, does not match object_count {scientific_count}.")
        ok = False
    else:
        print(f"OK: scientific_id_range {scientific_range} spans exactly "
              f"{scientific_count} ids, consistent with object_count.")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
