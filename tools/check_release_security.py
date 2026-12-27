# SPDX-License-Identifier: MIT OR Apache-2.0
"""Run a bounded owned malformed-input corpus using the MSVC sanitizer build."""

import argparse
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import traceback

from profile_support import ROOT, revision
from release_candidate import digest, failure_code, release_build, write


def check_network_corpus(worker, env, folder):
    header = struct.pack("<8sII", b"FCSTNET1", 2, 1)
    nodes = struct.pack("<12d", 0, 0, 0, 0, 1, 300, 1, 0, 0, 5, 0, 0)
    edge = struct.pack("<IId", 0, 1, 2)
    control = header + nodes + edge
    malformed = [
        b"", b"!" + control[1:], header[:15], control[:-1], control + b"!",
        header[:8] + struct.pack("<II", 100001, 1),
        header[:8] + struct.pack("<II", 2, 1000001),
        header + nodes + struct.pack("<IId", 0, 2, 1),
        header + nodes + struct.pack("<IId", 0, 0, 1),
        header + nodes + struct.pack("<IId", 0, 1, -1),
        header + nodes[:24] + struct.pack("<d", math.nan) + nodes[32:] + edge,
        header + bytes(48) + nodes[48:] + edge,
    ]
    for index, raw in enumerate([control, *malformed]):
        result = subprocess.run([str(worker), "--thermal-sparse-steady"], input=raw, cwd=worker.parent,
                                capture_output=True, timeout=20, env=env)
        (folder / f"network-{index}.log").write_bytes(result.stderr)
        if result.stderr or result.returncode != (1 if index else 0) or (index and result.stdout):
            raise ValueError("release_sanitizer_network")
        if not index:
            magic, a, b = struct.unpack("<8sdd", result.stdout)
            if magic != b"FCSTSOL1" or not (abs(a-305) <= 1e-8 and abs(b-307.5) <= 1e-8):
                raise ValueError("release_sanitizer_control")
    return {"network_malformed_cases": len(malformed), "network_valid_controls": 1,
            "network_corpus_sha256": digest(b"".join(struct.pack("<I", len(r)) + r for r in malformed))}


def check(folder):
    candidate = revision()
    folder.mkdir(parents=True)
    worker = release_build(candidate, folder / "sanitizer", sanitize=True)
    records = list((folder / "sanitizer/build").glob("CMakeFiles/*/CMakeCXXCompiler.cmake"))
    if len(records) != 1:
        raise ValueError("release_sanitizer_compiler")
    match = re.search(r'^set\(CMAKE_CXX_COMPILER "([^"]+)"\)$',
                      records[0].read_text(encoding="utf-8"), re.MULTILINE)
    if not match:
        raise ValueError("release_sanitizer_compiler")
    runtime = Path(match[1]).parent
    if not (runtime / "clang_rt.asan_dynamic-x86_64.dll").is_file():
        raise ValueError("release_sanitizer_runtime")
    env = dict(os.environ, PATH=str(runtime) + os.pathsep + os.environ["PATH"],
               ASAN_OPTIONS="halt_on_error=1:abort_on_error=1")
    fixture = (ROOT / "tests/fixtures/thermal/material-network.json").read_bytes()
    malformed = [b"", b"\xff", b"{}", b"[" * 512 + b"]" * 512,
                 b'{"contract_version":"1.0.0","contract_version":"1.0.0"}',
                 b'{"contract_version":"1.0.0","model":1e99999}', b" " * 1048577,
                 b'{"x":"' + b'a' * (1048576 + 1) + b'"}']
    malformed.extend(fixture[:length] for length in (1, 31, len(fixture) // 2, len(fixture) - 2))
    for index, raw in enumerate([fixture, *malformed]):
        result = subprocess.run([str(worker), "--thermal-prepare"], input=raw, cwd=worker.parent,
                                capture_output=True, timeout=20, env=env)
        (folder / f"case-{index}.log").write_bytes(result.stderr)
        if result.returncode == 0xC0000142:
            raise ValueError("release_sanitizer_initialization")
        if (result.returncode != (1 if index else 0) or result.stderr
                or json.loads(result.stdout)["status"] != ("failed" if index else "passed")):
            raise ValueError("release_sanitizer_corpus")
    return {"candidate": candidate, "sanitizer": "msvc-address",
            **check_network_corpus(worker, env, folder),
            "corpus_sha256": digest(b"".join(len(raw).to_bytes(8, "big") + raw for raw in malformed)),
            "malformed_cases": len(malformed), "valid_controls": 1, "status": "passed"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    args.report.unlink(missing_ok=True)
    try:
        write(args.report, check(args.logs.resolve()))
    except Exception as error:
        args.logs.mkdir(parents=True, exist_ok=True)
        (args.logs / "sanitizer-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        print("WP-19 sanitizer check failed (" + failure_code(error) + "). Diagnostics retained locally.")
        raise SystemExit(1)
