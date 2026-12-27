# SPDX-License-Identifier: MIT OR Apache-2.0
"""Round-trip the frozen sparse graph and native steady result through a portable project."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

from profile_support import ROOT
sys.path.insert(0, str(ROOT / "python"))
from fcst_app.arrays import libraries, write_arrays
from fcst_app import sparse
from fcst_app.persistence import Package, semantic_hash
from fcst_app.sparse_review import FIELD, MESH, PAGE_SIZE, SparseReview
from fcst_host.review import new_model, uid
from fcst_tools.release import digest


def project(ids, offsets, indices, temperatures):
    _, np = libraries()
    vertices = np.zeros((len(ids), 3))
    vertices[:, 0] = np.arange(len(ids))
    topology = offsets.tobytes() + indices.tobytes()
    mesh = write_arrays("conduction_mesh", digest(topology), {
        "index/entity_uuid": ids, "vertices": vertices,
        "connectivity/offsets": offsets, "connectivity/vertex_index": indices})
    model = new_model()
    model.update(project_id=uid(1), entities=[
        dict(id=uid(2), kind="frame", origin=[dict(value=0, unit="m")] * 3,
             rotation=np.eye(3).tolist()),
        dict(id=uid(3), kind="mesh", role="conduction", frame_id=uid(2),
             artifact=dict(path=MESH, sha256=digest(mesh), byte_length=len(mesh)))])
    field = write_arrays("result", semantic_hash(model), {
        "index/node_uuid": ids, "time": [0], "temperature": [temperatures]})
    return Package.create(model, [(uid(4), "mesh", MESH, mesh, []),
                                  (uid(5), "result", FIELD, field, [uid(4)])])


def graph():
    # Independent construction of the upper band and boundary-fill links.
    _, np = libraries()
    nodes = 100_000
    row = np.arange(nodes, dtype="<u8")
    last = np.minimum(row + 10, nodes - 1)
    last[:10] = 20
    offsets = np.zeros(nodes + 1, dtype="<u8")
    offsets[1:] = np.cumsum(last - row + 1)
    indices = np.arange(int(offsets[-1]), dtype="<u8") - np.repeat(
        offsets[:-1] - row, np.diff(offsets).astype(np.intp))
    ids = np.zeros((nodes, 16), dtype="u1")
    ids[:, 6], ids[:, 8] = 64, 128
    ids[:, 12:] = (row + 16).astype(">u4").view("u1").reshape(nodes, 4)
    return ids, offsets, indices


def application(folder, worker, offsets, indices, solution):
    """Use the shipped CLI for an actual edit, reopen, solve and result publication."""
    _, np = libraries()
    nodes = len(solution)
    a = np.repeat(np.arange(nodes), np.diff(offsets).astype(np.intp) - 1)
    b = np.delete(indices, offsets[:-1].astype(np.intp)).astype(np.intp)
    target = 300 + np.arange(nodes) % 17
    flow = target[a] - target[b]
    power = target - 300 + np.bincount(a, flow, minlength=nodes) - np.bincount(b, flow, minlength=nodes)
    correct = float(power[0])
    power[0] += 1
    values = np.zeros((nodes, 6))
    values[:, 0] = np.arange(nodes)
    values[:, 3:] = np.column_stack((power, np.ones(nodes), np.full(nodes, 300)))
    package = sparse.create(values, np.column_stack((a, b, np.ones(len(a)))), project_id=uid(1))
    (folder/"input.fcst").write_bytes(package.zip_bytes())

    def cli(*args):
        result = subprocess.run([sys.executable, "-m", "fcst_cli", *args], cwd=folder,
                                env=dict(os.environ, PYTHONPATH=str(ROOT/"python")),
                                capture_output=True, timeout=150, check=True)
        return json.loads(result.stdout)

    # A real JSON file larger than the previous 16 MiB budget, without padding.
    thermal = json.loads((ROOT/"tests/fixtures/thermal/material-network.json").read_bytes())
    thermal["model"]["assumptions"] = [f"{i:05d}" + "x"*251 for i in range(66000)]
    raw = json.dumps(thermal, separators=(",", ":")).encode()
    (folder/"thermal.json").write_bytes(raw)
    cli("spatial-solve", "thermal.json", "--worker", str(worker), "--output", "thermal-result.json")
    temperatures = [row["temperature_K"] for row in json.loads((folder/"thermal-result.json").read_bytes())["nodes"]]
    if len(raw) <= 16 * 1048576 or not np.allclose(temperatures, [305, 302.5, 300], rtol=0, atol=1e-7):
        raise ValueError("release_large_json_solve")

    edited = cli("project-edit", "input.fcst", "edited.fcst", "power_W", "0", str(correct), "--revision", "0")
    info = cli("project-inspect", "edited.fcst")
    started = time.perf_counter()
    solved = cli("solve-case", "edited.fcst", "--case", info["case_id"], "--worker", str(worker),
                 "--output", "solved.fcst")
    elapsed = time.perf_counter()-started
    saved = Package.open(folder/"solved.fcst")
    network = sparse.Network(saved.model, saved.files.__getitem__).restore(saved.files)
    if (info["solved"] or info["revision"] != 1 or not solved["saved"] or network.temperatures is None
            or solved["worker_sha256"] != digest(worker.read_bytes()) or network.rows[0,3] != correct
            or network.identity != edited["semantic_hash"] or network.identity != solved["semantic_hash"]
            or network.nodes != nodes or network.links != len(a) or len(network.raw) <= 1048576
            or not np.allclose(network.temperatures, solution, rtol=0, atol=1e-8)):
        raise ValueError("release_application_solve")
    started = time.perf_counter()
    for offset in range(0, nodes, PAGE_SIZE):
        page = network.page("nodes", offset)
        if not np.allclose(page["columns"]["temperature_K"], target[offset:offset+PAGE_SIZE], rtol=0, atol=1e-8):
            raise ValueError("release_application_page")
    inspected = time.perf_counter()
    for offset in range(0, len(a), PAGE_SIZE):
        page = network.page("links", offset)["columns"]
        if (page["source"] != a[offset:offset+PAGE_SIZE].tolist()
                or page["target"] != b[offset:offset+PAGE_SIZE].tolist()):
            raise ValueError("release_application_page")
    return dict(input_bytes=len(network.raw), input_sha256=digest(network.raw), revision=network.revision,
                worker_sha256=solved["worker_sha256"], solve_seconds=elapsed,
                inspection_seconds=inspected-started, paging_seconds=time.perf_counter()-inspected,
                maximum_error_K=float(np.max(np.abs(network.temperatures-target))))


def measure(folder, worker):
    _, np = libraries()
    ids, offsets, indices = graph()
    solution = np.fromfile(folder / "solution.f64", dtype="<f8")
    if solution.shape != (100_000,):
        raise ValueError("release_field_size")
    path = folder / "sparse.fcst"
    path.write_bytes(project(ids, offsets, indices, solution).zip_bytes())
    view = SparseReview(path)
    if (view.nodes, view.links) != (100_000, 1_000_000):
        raise ValueError("release_review_size")
    started = time.perf_counter()
    nodes = links = 0
    pages = {"nodes": 0, "links": 0}
    for page in view.pages("nodes"):
        columns = page["columns"]
        count = len(columns["id"])
        stop = nodes + count
        if (page["offset"] != nodes or not 0 < count <= PAGE_SIZE
                or columns["id"] != [uid(i + 16) for i in range(nodes, stop)]
                or columns["link_count"] != (np.diff(offsets[nodes:stop+1]) - 1).tolist()
                or not np.allclose(columns["temperature_K"], 300 + np.arange(nodes, stop) % 17,
                                   rtol=0, atol=1e-8)):
            raise ValueError("release_review_node")
        nodes = stop
        pages["nodes"] += 1
    inspected = time.perf_counter()
    # Verify every pair, including pages that split a row.
    targets = np.delete(indices, offsets[:-1].astype(np.intp))
    sources = np.repeat(np.arange(view.nodes), np.diff(offsets).astype(np.intp) - 1)
    for page in view.pages("links"):
        columns = page["columns"]
        count = len(columns["source"])
        stop = links + count
        if (page["offset"] != links or not 0 < count <= PAGE_SIZE
                or columns["source"] != sources[links:stop].tolist()
                or columns["target"] != targets[links:stop].tolist()):
            raise ValueError("release_review_link")
        pages["links"] += 1
        links = stop
    ended = time.perf_counter()
    if (nodes, links) != (view.nodes, view.links):
        raise ValueError("release_review_incomplete")
    actual = application(folder, worker, offsets, indices, solution)
    return dict(application=actual, application_inspection=max(inspected-started, actual["inspection_seconds"]),
                large_application_paging=max(ended-inspected, actual["paging_seconds"]),
                review=dict(nodes=nodes, links=links, page_size=PAGE_SIZE, pages=pages,
                            topology_sha256=digest(offsets.tobytes() + indices.tobytes()),
                            project_sha256=digest(path.read_bytes()), field_sha256=digest(solution.tobytes())))


if __name__ == "__main__":
    print(json.dumps(measure(Path.cwd(), Path(sys.argv[1])), allow_nan=False))
