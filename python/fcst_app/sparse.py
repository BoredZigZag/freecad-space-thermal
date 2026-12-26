# SPDX-License-Identifier: MIT OR Apache-2.0
"""Portable, editable steady networks. Only the native worker solves the equations."""
from copy import deepcopy
from hashlib import sha256
import math
import struct
import uuid

from fcst_contracts import verify_artifact
from .persistence import Package, reject, semantic_hash
from .sparse_review import PAGE_SIZE

FLAG = "--thermal-sparse-steady"
HEADER = struct.Struct("<8sII")
NODE = struct.Struct("<6d")
LINK = struct.Struct("<IId")
MAX_NODES, MAX_LINKS = 100_000, 1_000_000
FIELDS = {"power_W": 24, "sink_W_K": 32, "reservoir_K": 40, "conductance_W_K": 8}


def numpy():
    try:
        import numpy as np
    except ImportError:
        reject("arrays_unavailable")
    return np


def decode(raw):
    if len(raw) < HEADER.size:
        reject("sparse_header")
    magic, n, m = HEADER.unpack_from(raw)
    if (magic != b"FCSTNET1" or not 1 <= n <= MAX_NODES or m > MAX_LINKS
            or len(raw) != HEADER.size + NODE.size*n + LINK.size*m):
        reject("sparse_size")
    np = numpy()
    nodes = np.frombuffer(raw, "<f8", 6*n, HEADER.size).reshape(n, 6)
    links = np.frombuffer(raw, [("a", "<u4"), ("b", "<u4"), ("g", "<f8")], m, HEADER.size + NODE.size*n)
    a, b, g = links["a"], links["b"], links["g"]
    if (not np.isfinite(nodes).all() or (nodes[:, 4:] < 0).any()
            or not np.isfinite(g).all() or (g <= 0).any() or (a >= b).any() or (b >= n).any()
            or (a[1:] < a[:-1]).any() or ((a[1:] == a[:-1]) & (b[1:] <= b[:-1])).any()):
        reject("sparse_values")
    return nodes, links


def reference(raw):
    digest = sha256(raw).hexdigest()
    return dict(path="mesh/" + digest + ".fcsts", byte_length=len(raw), sha256=digest)


def create(nodes, links, *, project_id=None):
    """Rows are (x,y,z,power,sink conductance,reservoir K) and (i,j,conductance)."""
    if not 1 <= len(nodes) <= MAX_NODES or len(links) > MAX_LINKS:
        reject("sparse_size")
    np = numpy()
    data = np.asarray(nodes)
    edges = np.asarray(links)
    if (data.shape != (len(nodes), 6) or data.dtype.kind not in "iuf"
            or len(links) and (edges.shape != (len(links), 3) or edges.dtype.kind not in "iuf"
                or not np.isfinite(edges).all() or (edges[:, :2] < 0).any()
                or (edges[:, :2] >= len(nodes)).any() or (np.floor(edges[:, :2]) != edges[:, :2]).any())):
        reject("sparse_values")
    packed = np.empty(len(links), dtype=[("a", "<u4"), ("b", "<u4"), ("g", "<f8")])
    if len(links):
        packed["a"], packed["b"], packed["g"] = edges.T
    raw = HEADER.pack(b"FCSTNET1", len(nodes), len(links)) + data.astype("<f8").tobytes() + packed.tobytes()
    ref = reference(raw)
    project_id = project_id or str(uuid.uuid4())
    def key(name):
        return str(uuid.uuid5(uuid.UUID(project_id), name))
    zero = dict(value=0, unit="s")
    model = dict(contract_version="1.0.0", minimum_reader="1.0.0", project_id=project_id, revision=0,
                 source_maps=[], mappings=[], attachments=[], assumptions=[], limitations=[], entities=[
        dict(id=key("frame"), kind="frame", origin=[dict(value=0, unit="m")]*3, rotation=np.eye(3).tolist()),
        dict(id=key("mesh"), kind="mesh", label="Steady network", frame_id=key("frame"),
             role="conduction", artifact=ref),
        dict(id=key("environment"), kind="environment", frame_id=key("frame"),
             epoch="2000-01-01T00:00:00", time_scale="TAI", time_origin=zero,
             background_temperature=dict(value=0, unit="K"), solar_flux=dict(value=0, unit="W/m2")),
        dict(id=key("steady"), kind="case", label="Steady conduction", mode="steady",
             start=zero, end=zero, environment_id=key("environment"), overlays=[], load_ids=[], control_ids=[])])
    return Package.create(model, [(key(ref["path"]), "mesh", ref["path"], raw, [])])


def mesh(model):
    matches = [e for e in model["entities"] if e["kind"] == "mesh" and e["artifact"]["path"].endswith(".fcsts")]
    if not matches:
        return None
    if (sorted(e["kind"] for e in model["entities"]) != ["case", "environment", "frame", "mesh"]
            or matches[0]["role"] != "conduction" or model["attachments"] or model["mappings"]):
        reject("sparse_mixed_model")
    case = next(e for e in model["entities"] if e["kind"] == "case")
    environment = next(e for e in model["entities"] if e["kind"] == "environment")
    if (case["mode"] != "steady" or case["overlays"] or case["control_ids"] or case["load_ids"]
            or environment["solar_flux"]["value"] != 0 or environment["background_temperature"]["value"] != 0):
        reject("sparse_case")
    return matches[0]


def validate_edit(change):
    if (not isinstance(change, dict) or set(change) != {"field", "index", "value"}
            or not isinstance(change["field"], str) or change["field"] not in FIELDS
            or type(change["index"]) is not int or change["index"] < 0
            or type(change["value"]) not in (int, float) or not math.isfinite(change["value"])):
        reject("sparse_edit")


def edited(model, raw, change):
    validate_edit(change)
    entity = deepcopy(mesh(model))
    if not entity:
        reject("sparse_mesh")
    verify_artifact(entity["artifact"], raw)
    nodes, links = decode(raw)
    index, field = change["index"], change["field"]
    is_link = field == "conductance_W_K"
    if index >= (len(links) if is_link else len(nodes)):
        reject("sparse_index")
    start = HEADER.size + (len(nodes)*NODE.size + index*LINK.size if is_link else index*NODE.size)
    data = bytearray(raw)
    struct.pack_into("<d", data, start + FIELDS[field], change["value"])
    decode(data)
    entity["artifact"] = reference(data)
    return entity, bytes(data)


def apply(store, revision, field, index, value):
    model = store.snapshot()
    return store.apply("local-analyst", {"sparse.apply"}, model["project_id"], revision, str(uuid.uuid4()),
                       dict(field=field, index=index, value=value), operation="sparse.apply")


def check_anchors(sinks, a, b):
    # A floating component can satisfy every balance at arbitrary temperature.
    # Recheck this on imported results even if the native worker never ran.
    if (sinks > 0).all():
        return
    parent = list(range(len(sinks)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in zip(a, b):
        parent[root(int(j))] = root(int(i))
    anchored = {root(i) for i, g in enumerate(sinks) if g > 0}
    if any(root(i) not in anchored for i in range(len(parent))):
        reject("sparse_unanchored")


class Network:
    def __init__(self, model, read_file):
        self.model = model
        entity = mesh(model)
        if entity is None:
            reject("sparse_mesh")
        self.case_id = next(e["id"] for e in model["entities"] if e["kind"] == "case")
        self.identity = semantic_hash(model)
        self.revision = int(model["revision"])
        self.namespace = uuid.UUID(entity["id"])
        self.raw = read_file(entity["artifact"]["path"])
        verify_artifact(entity["artifact"], self.raw)
        self.rows, self.edges = decode(self.raw)
        self.nodes, self.links = len(self.rows), len(self.edges)
        np = numpy()
        self.offsets = np.searchsorted(self.edges["a"], np.arange(self.nodes+1, dtype="<u4"))
        self.temperatures = None
        self.prefix = f"results/sparse/{self.identity}/{self.revision}/"

    def request(self, case_id):
        if case_id != self.case_id:
            reject("unknown_case")
        return self.raw

    def accept(self, raw):
        self.temperatures = self._validated(raw)

    def _validated(self, raw):
        if len(raw) != 8 + 8*self.nodes or raw[:8] != b"FCSTSOL1":
            reject("sparse_result")
        np = numpy()
        t = np.frombuffer(raw, "<f8", offset=8)
        if not np.isfinite(t).all() or (t < 0).any():
            reject("sparse_result")
        # Recompute every nodal balance using the original physical inputs.
        a, b, g = self.edges["a"], self.edges["b"], self.edges["g"]
        check_anchors(self.rows[:, 4], a, b)
        with np.errstate(over="ignore", invalid="ignore"):
            flow = g*(t[a]-t[b])
            out = np.bincount(a, weights=flow, minlength=self.nodes) - np.bincount(b, weights=flow, minlength=self.nodes)
            residual = out + self.rows[:, 4]*(t-self.rows[:, 5]) - self.rows[:, 3]
        if not np.isfinite(residual).all() or np.max(np.abs(residual)) > 1e-8:
            reject("sparse_balance")
        return t

    def restore(self, files):
        names = [p for p in files if p.startswith(self.prefix) and p.endswith(".fcstt")]
        if names:
            if len(names) != 1:
                reject("sparse_result_ambiguous")
            self.accept(files[names[0]])
        return self

    def attach(self, store, raw, worker_hash):
        temperatures = self._validated(raw)
        with store.transaction():
            state = store.state()
            if state["model"] != self.model:
                reject("stale_result")
            name = self.prefix + worker_hash + ".fcstt"
            existing = {a[2]:a[3] for a in store._artifacts() if a[2].startswith(self.prefix)}
            if existing:
                if existing != {name:raw}:
                    reject("sparse_result_conflict")
            else:
                result_id = str(uuid.uuid4())
                store._insert_artifact(state, result_id, "result", name, raw)
                state["derived"].append(dict(id=result_id, kind="solve", revision=self.revision, stale=False,
                    semantic_hash=self.identity, dependencies=[e["id"] for e in self.model["entities"]]))
                store._write(state)
        self.temperatures = temperatures

    def page(self, kind, offset=0, limit=PAGE_SIZE, sample=0):
        total = self.nodes if kind == "nodes" else self.links
        if (kind not in ("nodes", "links") or type(offset) is not int or not 0 <= offset <= total
                or type(limit) is not int or not 1 <= limit <= PAGE_SIZE or type(sample) is not int or sample != 0):
            reject("sparse_review_query")
        end = min(total, offset+limit)
        if kind == "nodes":
            rows = self.rows[offset:end]
            ids = [str(uuid.uuid5(self.namespace, str(i))) for i in range(offset, end)]
            bounds = self.offsets[offset:end+1]
            columns = dict(id=ids, position_m=rows[:, :3].tolist(), power_W=rows[:, 3].tolist(),
                           sink_W_K=rows[:, 4].tolist(), reservoir_K=rows[:, 5].tolist(),
                           first_link=bounds[:-1].tolist(), link_count=(bounds[1:]-bounds[:-1]).tolist())
            if self.temperatures is not None:
                columns["temperature_K"] = self.temperatures[offset:end].tolist()
        else:
            rows = self.edges[offset:end]
            columns = dict(source=rows["a"].tolist(), target=rows["b"].tolist(), conductance_W_K=rows["g"].tolist())
        return dict(kind=kind, offset=offset, total=total, next_offset=end if end < total else None,
                    semantic_hash=self.identity, revision=self.revision, case_id=self.case_id, columns=columns)
