"""Verify T01C replay without rewriting the historical IAPWS-95 certificate.

The EOS solver and floating-point arithmetic can differ by platform. Only
identified floating-point diagnostics have a bounded replay allowance; the
grid, schema, version, statuses and provenance remain exact.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

REFERENCE_SHA256 = "f2863c683379d7190bb7463732f7afeb8a451fd8f42d0c7f51f54d2447d6a789"
# Observed 20 Dec CI: maximum meaningful relative deviation 7.54e-11.
# Near-zero algebraic residuals use absolute bounds, not relative error.
RESPONSE_RTOL = 1e-9
ABSOLUTE_TOLERANCES = {
    "flat_closure": 1e-13,
    "flat_closure_error": 1e-13,
    "sound_bulk_relative_error": 1e-13,
    "plucker_residual": 1e-18,
    "normalized_plucker_residual": 1e-14,
}


def canonical_digest(obj):
    return hashlib.sha256(json.dumps(
        obj, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()).hexdigest()


def load_json(path):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"duplicate JSON key: {key}")
            out[key] = value
        return out
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)


def verify_replay(expected, actual):
    if canonical_digest(expected) != REFERENCE_SHA256:
        raise ValueError("historical T01C reference digest changed")
    count = 0

    def compare(a, b, path=()):
        nonlocal count
        name = ".".join(map(str, path))
        if type(a) is not type(b):
            raise ValueError(f"{name}: type changed")
        if isinstance(a, dict):
            if a.keys() != b.keys():
                raise ValueError(f"{name}: fields changed")
            for key in a:
                compare(a[key], b[key], path + (key,))
        elif isinstance(a, list):
            if len(a) != len(b):
                raise ValueError(f"{name}: length changed")
            for i, (x, y) in enumerate(zip(a, b)):
                compare(x, y, path + (i,))
        else:
            count += 1
            if isinstance(b, float) and not math.isfinite(b):
                raise ValueError(f"{name}: nonfinite")
            # Exact metadata, chart coordinates, grid order, version and labels.
            in_point = len(path) >= 3 and path[0] == "control_points"
            if in_point and len(path) == 3 and path[-1] in ABSOLUTE_TOLERANCES:
                if abs(a-b) > ABSOLUTE_TOLERANCES[path[-1]]:
                    raise ValueError(f"{name}: absolute replay deviation {a!r} -> {b!r}")
            elif in_point and (
                (len(path) == 4 and path[2] in ("raw_channels", "dimensionless_channels"))
                or (len(path) == 3 and path[-1] == "sound_bulk_modulus_MPa")
            ):
                if b <= 0 or not math.isclose(a, b, rel_tol=RESPONSE_RTOL, abs_tol=0):
                    raise ValueError(f"{name}: response replay deviation {a!r} -> {b!r}")
            elif a != b:
                raise ValueError(f"{name}: exact value changed")
    compare(expected, actual)
    if actual["overall_status"] != "PASS_CONTROL":
        raise ValueError("T01C failed")
    for point in actual["control_points"]:
        if (point["status"] != "PASS_CONTROL"
                or not 0 <= point["flat_closure_error"] < 1e-8
                or not 0 <= point["sound_bulk_relative_error"] < 1e-8
                or not 0 <= point["normalized_plucker_residual"] < 1e-12
                or abs(point["plucker_residual"]) > 1e-12):
            raise ValueError("T01C scientific control failed")
    return count


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("expected", type=Path)
    p.add_argument("actual", type=Path)
    args = p.parse_args()
    n = verify_replay(load_json(args.expected), load_json(args.actual))
    print(f"PASS T01C bounded replay | {n} leaf fields | original reference SHA256 {REFERENCE_SHA256}")


if __name__ == "__main__":
    main()
