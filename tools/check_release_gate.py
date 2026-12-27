# SPDX-License-Identifier: MIT OR Apache-2.0
"""Prepare a candidate-bound v1 decision and publish only an approved, cleared release."""

import argparse
import csv
import json
import math
import re
from pathlib import Path
import subprocess
import traceback

from check_foundation_handoff import check as foundation
from check_host import assess as assess_host, input_hashes as host_inputs
from profile_support import ROOT, revision
from release_candidate import (NATIVE, POLICY_PATH, Scanner, clear_assets, digest, encoded,
                               files_in_zip, load, read_assets, write)
from fcst_tools.gate import evaluate
from fcst_tools.mcp import assess as assess_mcp
from fcst_tools.privacy import inspect_git
from fcst_tools.release import ASSETS, INSTALL


POLICY = ROOT / "ci/release-qualification.json"
REPOSITORY = "BoredZigZag/freecad-space-thermal"
SUBDIVISION = {
    "discretization": ["SUB-1a", "SUB-1b", "SUB-2a", "SUB-2b", "SUB-3b"],
    "host": ["SUB-1c", "SUB-2-host", "SUB-3a", "SUB-3-host"],
}


def subdivision_receipts(reports, candidate):
    """Retain the exact per-build witnesses after Foundation checks their inputs and criteria."""
    receipts = {}
    for path in reports.rglob("verification.json"):
        verification = load(path)
        preset = verification["preset"]
        if preset in receipts or verification["candidate"] != candidate:
            raise ValueError("release_subdivision_configuration")
        worker = load(path.parent / "thermal.json")["binary_sha256"]["worker"]
        receipts[preset] = {"worker_sha256": worker}
        for name, required in SUBDIVISION.items():
            raw = (path.parent / (name + ".json")).read_bytes()
            report = json.loads(raw)
            cases = [row for row in report["cases"] if row["id"].startswith("SUB-")]
            if (report["candidate"] != candidate or report["worker_sha256"] != worker
                    or evaluate(required, cases)["status"] != "passed"):
                raise ValueError("release_subdivision_evidence")
            receipts[preset][name] = {"cases": required, "report_sha256": digest(raw)}
    if set(receipts) != {"windows-debug", "windows-release"}:
        raise ValueError("release_subdivision_configuration")
    return receipts


def report_file(reports, name, candidate, field):
    matches = []
    for path in reports.rglob(name):
        if (path.parent / "verification.json").is_file():
            check = load(path.parent / "verification.json")
            if check["preset"] == "windows-release" and check["candidate"] == candidate:
                matches.append(load(path))
    if len(matches) != 1:
        raise ValueError("release_foundation_binding")
    return matches[0][field]


def check_capacity(capacity):
    if (not isinstance(capacity, dict)
            or [capacity.get(k) for k in ("model", "member", "package", "message")]
            != [1 << 30, 1 << 30, 5 << 30, 1 << 20]
            or type(capacity.get("roundtrip_bytes")) is not int
            or not 1 << 30 < capacity["roundtrip_bytes"] <= 5 << 30
            or type(capacity.get("peak_commit_bytes")) is not int
            or not 0 < capacity["peak_commit_bytes"] <= 512 << 20):
        raise ValueError("release_capacity_limit")


def performance_holds(data, candidate, worker, policy):
    if (data["candidate"], data["worker_sha256"], data["workload_sha256"]) != (
            candidate, worker, digest((ROOT / "engine/tests/release_subject.cpp").read_bytes())):
        raise ValueError("release_performance_binding")
    limits = policy["limits"]
    sparse = data["sparse"]
    if (sparse["nodes"], sparse["links"], sparse["nonzeros"]) != (100_000, 1_000_000, 2_100_000):
        raise ValueError("release_performance_workload")
    reference = load(ROOT / policy["reference_hardware"])["hardware"]
    review = data["review"]
    app = data.get("application", {})
    check_capacity(data.get("capacity"))
    if (data["schema_version"] != 4
            or app.get("worker_sha256") != worker
            or app.get("input_sha256") != policy["network_sha256"] or app.get("input_bytes") != 20800016
            or app.get("revision") != 1 or type(app.get("maximum_error_K")) not in (int, float)
            or not 0 <= app["maximum_error_K"] <= 1e-8):
        raise ValueError("release_application_binding")
    if (sparse["candidate"] != candidate
            or sparse["configuration"] != "Release"
            or (review["nodes"], review["links"], review["page_size"]) != (100_000, 1_000_000, 1024)
            or review["pages"] != {"nodes": 98, "links": 977}
            or review["topology_sha256"] != policy["topology_sha256"]
            or any(not re.fullmatch("[a-f0-9]{64}", value) for value in
                   (review["project_sha256"], review["field_sha256"], data["subject_sha256"]))
            or type(data["application_peak_commit_bytes"]) is not int or data["application_peak_commit_bytes"] <= 0):
        raise ValueError("release_review_binding")
    if type(sparse["maximum_error_K"]) not in (int, float) or not 0 <= sparse["maximum_error_K"] <= 1e-8:
        raise ValueError("release_performance_oracle")
    disposition = policy["approved_performance_dispositions"]
    holds = []

    def check(case, value, limit):
        passed = type(value) in (int, float) and math.isfinite(value) and 0 < value <= limit
        approved = disposition.get(case)
        if not passed and not (approved and approved.get("candidate") == candidate
                               and approved.get("observed") == value and approved.get("decision")):
            holds.append(case)

    if data["reference_hardware"] is not True or data["hardware_sha256"] != digest(encoded(reference)):
        holds.append("reference_hardware")
    check("sparse_solution_time", sparse["solve_seconds"], limits["sparse_solve_seconds"])
    check("sparse_peak_memory", sparse["peak_worker_commit_bytes"], limits["sparse_peak_worker_commit_bytes"])
    check("application_solve", app["solve_seconds"], limits["sparse_solve_seconds"])
    check("application_memory", data["application_peak_commit_bytes"], limits["sparse_peak_worker_commit_bytes"])
    check("network_inspection", app["inspection_seconds"], limits["inspection_seconds"])
    check("network_paging", app["paging_seconds"], 1)
    check("inspection", data["application_inspection"], limits["inspection_seconds"])
    check("ui_acknowledgement", data.get("ui_acknowledgement_seconds"), limits["ui_acknowledgement_seconds"])
    check("large_application_paging", data["large_application_paging"], 1)
    return holds


def check_rollback(offline, previous, candidate):
    prior, assets = read_assets(previous)
    worker = digest(files_in_zip(assets[INSTALL["engine"]])[NATIVE])
    expected = [{"phase": phase, "worker_sha256": worker, "status": "passed",
                 "workbench_sha256": prior["assets"][INSTALL["workbench"]]}
                for phase in ("before", "restored")]
    if (offline.get("schema_version") != 2 or offline.get("status") != "passed"
            or offline.get("network") != "no_up_adapter_before_or_after"
            or prior["candidate"] == candidate or offline.get("previous_candidate") != prior["candidate"]
            or offline.get("previous_assets") != prior["assets"] or offline.get("prior_checks") != expected):
        raise ValueError("release_rollback_binding")


def check_offline(offline, manifest, worker, previous):
    from cache_downloads import wheel_hashes

    check_rollback(offline, previous, manifest["candidate"])
    pinned_host = load(ROOT / "ci/host-profile.json")["platforms"]["Windows"]["sha256"]
    hdf5_wheels = wheel_hashes([ROOT / "ci/requirements.lock"])[("h5py", "3.12.1")]
    if ((offline.get("candidate"), offline.get("assets")) != (manifest["candidate"], manifest["assets"])
            or offline.get("host_sha256") != pinned_host or offline.get("host_hdf5_wheel_sha256") not in hdf5_wheels
            or any(offline.get(key) != "passed" for key in
                   ("status", "migration", "minimum_reader", "uninstall", "rollback"))):
        raise ValueError("release_offline_binding")
    native, host, mcp = (offline[key] for key in ("native", "workbench", "mcp"))
    backend = native["backends"]["backend"]
    if (native["build"]["engine"] != "fcst_native" or native["backends"]["status"] != "passed"
            or backend["execution_mode"] != "fcst_native" or backend["external_reference"] is not False
            or backend["source_revision"] != manifest["candidate"] or backend["linear"] != "fcst_sparse_lu"
            or native["build"]["source_revision"] != manifest["candidate"]
            or native["isolation"]["app_container"] is not True
            or native["isolation"]["network_denied"] is not True
            or native["isolation"]["capabilities"] != 0
            or native["loaded_modules"].get("fcst-worker.exe") != "installed"
            or native["loaded_modules"].get("kernel32.dll") != "windows_system"
            or set(native["loaded_modules"].values()) != {"installed", "windows_system"}
            or host["worker_sha256"] != worker
            or host["asset_sha256"] != offline["host_sha256"]):
        raise ValueError("release_execution_identity")
    assess_host(host, manifest["candidate"], host_inputs(), load(ROOT / "ci/host-acceptance.json"))
    assess_mcp(mcp, manifest["candidate"], worker)


def gate(directory, reports, offline, performance, security, q2, previous):
    manifest, assets = read_assets(directory)
    candidate = revision()
    if manifest["candidate"] != candidate:
        raise ValueError("release_checkout_identity")
    policy = load(POLICY)
    worker = digest(files_in_zip(assets[INSTALL["engine"]])[NATIVE])
    native_release = report_file(reports, "thermal.json", candidate, "binary_sha256")["worker"]
    if native_release != worker:
        raise ValueError("release_worker_not_tested_by_foundation")
    established = foundation(reports)
    if established["gate"]["status"] != "passed" or established["candidate"] != candidate:
        raise ValueError("release_foundation_binding")
    subdivisions = subdivision_receipts(reports, candidate)
    check_offline(offline, manifest, worker, previous)
    if performance["sparse"]["compiler_version"] != offline["native"]["build"]["compiler_version"]:
        raise ValueError("release_performance_compiler")
    if (security.get("candidate") != candidate or security.get("status") != "passed"
            or security.get("sanitizer") != "msvc-address" or security.get("valid_controls") != 1
            or security.get("malformed_cases") != 12 or security.get("network_malformed_cases") != 12
            or security.get("network_valid_controls") != 1):
        raise ValueError("release_security_binding")
    measured = {**performance, "ui_acknowledgement_seconds":
                offline["workbench"]["cancellation_acknowledgement_seconds"]}
    holds = performance_holds(measured, candidate, worker, policy)
    with (ROOT / "plans/work-packages.csv").open(newline="", encoding="utf-8") as stream:
        advanced = next(row for row in csv.DictReader(stream) if row["id"] == "WP-20")
    required = policy["q2_required_cases"]
    q2_ready = bool(advanced["status"] == "complete" and required and q2 and q2.get("candidate") == candidate
                    and q2.get("worker_sha256") == worker
                    and evaluate(required, q2.get("cases", []))["status"] == "passed")
    radiation = report_file(reports, "radiation.json", candidate, "scaling")
    release_version = int(manifest["version"].split(".")[0]) == policy["source_version_major"]
    return {"schema_version": 1, "candidate": candidate, "version": manifest["version"],
            "assets": manifest["assets"], "worker_sha256": worker,
            "qualification_policy_sha256": digest(POLICY.read_bytes()),
            "foundation_sha256": digest(encoded(established)), "offline_sha256": digest(encoded(offline)),
            "security_sha256": digest(encoded(security)),
            "performance_sha256": digest(encoded(performance)), "q2_sha256": digest(encoded(q2)) if q2 else None,
            "q1": "held" if holds else "passed", "q2": "passed" if q2_ready else "held",
            "performance_holds": holds, "offline_profiles": policy["offline_profiles"],
            "application": {key: measured["application"][key] for key in (
                "input_bytes", "input_sha256", "solve_seconds", "inspection_seconds", "paging_seconds", "maximum_error_K")},
            "measurements": {key: measured[key] for key in (
                "hardware_sha256", "workload_sha256", "subject_sha256", "application_inspection",
                "large_application_paging", "application_peak_commit_bytes", "ui_acknowledgement_seconds")},
            "sparse": {key: measured["sparse"][key] for key in (
                "compiler_version", "configuration", "nodes", "links", "nonzeros",
                "solve_seconds", "peak_worker_commit_bytes", "maximum_error_K")},
            "radiation_scaling": radiation,
            "subdivision": subdivisions,
            "publication": "ready" if release_version and q2_ready and not holds else "held"}


def prepare(directory, report, reproduced_worker, output):
    manifest, assets = read_assets(directory)
    if (report["candidate"], report["assets"]) != (manifest["candidate"], manifest["assets"]):
        raise ValueError("release_publication_binding")
    clearance = clear_assets(manifest, assets, expected_worker=reproduced_worker.read_bytes())
    if clearance != load(directory / "asset-clearance.json") or clearance["native_sha256"] != report["worker_sha256"]:
        raise ValueError("release_publication_binding")
    notes = ("# FreeCAD Space Thermal " + report["version"] + "\n\n"
             "Windows x64 native engine and FreeCAD 1.1.4 workbench. "
             "See the qualification summary for the tested candidate, profiles, and radiation scaling.\n").encode()
    outputs = {"release-manifest.json": encoded(manifest), "qualification.json": encoded(report),
               "release-notes.md": notes, "asset-clearance.json": encoded(clearance)}
    scanner = Scanner(load(POLICY_PATH))
    for name, raw in outputs.items():
        scanner.scan(name, raw)
    inspect_git(scanner, ROOT, manifest["candidate"], False)
    if scanner.findings:
        raise ValueError("release_final_publication_clearance")
    output.mkdir(parents=True)
    for name, raw in {**outputs, **assets}.items():
        (output / name).write_bytes(raw)


def publish(directory, report):
    if report["publication"] != "ready":
        raise ValueError("release_publication_held")
    tag = "v" + report["version"]
    ref = subprocess.check_output(["gh", "api", f"repos/{REPOSITORY}/git/ref/tags/{tag}"], cwd=ROOT)
    target = json.loads(ref)["object"]
    if (target.get("sha"), target.get("type")) != (report["candidate"], "commit"):
        raise ValueError("release_remote_tag_mismatch")
    names = (*ASSETS, "release-manifest.json", "qualification.json", "asset-clearance.json")
    if {p.name for p in directory.iterdir()} != {*names, "release-notes.md"}:
        raise ValueError("release_publication_inventory")
    uploads = [directory / name for name in names]
    subprocess.run(["gh", "release", "create", tag, "--repo", REPOSITORY, "--verify-tag",
                    "--title", f"FreeCAD Space Thermal {tag}", "--notes-file", str(directory / "release-notes.md"),
                    *map(str, uploads)], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("assets", "previous", "foundation", "offline", "performance", "security", "report", "logs"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--q2", type=Path)
    parser.add_argument("--reproduced-worker", type=Path)
    parser.add_argument("--dist", type=Path)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    try:
        args.report.unlink(missing_ok=True)
        report = gate(args.assets, args.foundation, load(args.offline), load(args.performance), load(args.security),
                      load(args.q2) if args.q2 else None, args.previous)
        scanner = Scanner(load(POLICY_PATH))
        scanner.scan(args.report.name, encoded(report))
        if scanner.findings:
            raise ValueError("release_report_clearance")
        write(args.report, report)
        if args.dist:
            if not args.reproduced_worker or report["publication"] != "ready":
                raise ValueError("release_publication_held")
            prepare(args.assets, report, args.reproduced_worker, args.dist)
        if args.publish:
            if not args.dist:
                raise ValueError("release_missing_distribution")
            publish(args.dist, report)
        if report["q1"] != "passed":
            print("WP-19 Q1 qualification held. See the bounded gate report.")
            return 1
    except Exception:
        args.logs.mkdir(parents=True, exist_ok=True)
        (args.logs / "release-gate-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        print("WP-19 release gate failed. Diagnostics retained locally.")
        return 1
    print("WP-19 Q1 qualification passed. v1 publication " + report["publication"] + ".")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
