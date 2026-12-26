# SPDX-License-Identifier: MIT OR Apache-2.0
"""Round-trip the frozen sparse graph and native steady result through a portable project."""

import json
from pathlib import Path
import sys
import time

from profile_support import ROOT
sys.path.insert(0, str(ROOT / "python"))
from fcst_app.arrays import libraries, write_arrays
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


def measure(folder):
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
    return dict(application_inspection=inspected-started, large_application_paging=ended-inspected,
                review=dict(nodes=nodes, links=links, page_size=PAGE_SIZE, pages=pages,
                            topology_sha256=digest(offsets.tobytes() + indices.tobytes()),
                            project_sha256=digest(path.read_bytes()), field_sha256=digest(solution.tobytes())))


if __name__ == "__main__":
    print(json.dumps(measure(Path.cwd()), allow_nan=False))
