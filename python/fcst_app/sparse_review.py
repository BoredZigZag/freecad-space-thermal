# SPDX-License-Identifier: MIT OR Apache-2.0
"""Read-only pages for node-indexed conduction meshes and their temperature fields."""

import uuid

from .arrays import libraries, read_arrays
from .persistence import Package, reject, semantic_hash

PAGE_SIZE = 1024
MESH = "mesh/node-stencils-v1.h5"
FIELD = "results/node-temperatures-v1.h5"


class SparseReview:
    """Each row starts with its own vertex, then the other ends of its links."""

    def __init__(self, path):
        package = path if isinstance(path, Package) else Package.open(path)
        records = {r["artifact"]["path"]: r for r in package.manifest["artifacts"]}
        meshes = [e for e in package.model["entities"] if e["kind"] == "mesh"
                  and e["role"] == "conduction" and e["artifact"]["path"] == MESH]
        if (len(meshes) != 1 or FIELD not in records or records[MESH]["role"] != "mesh"
                or records[FIELD]["role"] != "result"
                or records[MESH]["id"] not in records[FIELD]["dependencies"]):
            reject("sparse_review_artifacts")
        mesh = read_arrays(package.files[MESH])["arrays"]
        result = read_arrays(package.files[FIELD])
        self.semantic_hash = semantic_hash(package.model)
        if result["semantic_hash"] != self.semantic_hash:
            reject("sparse_review_stale")
        _, np = libraries()
        fields = result["arrays"]
        self._ids = mesh["index/entity_uuid"]
        self._vertices = mesh["vertices"]
        self.nodes = len(self._ids)
        offsets = mesh["connectivity/offsets"]
        indices = mesh["connectivity/vertex_index"]
        if (len(self._vertices) != self.nodes or "temperature" not in fields
                or not np.array_equal(self._ids, fields["index/node_uuid"])
                or not np.array_equal(indices[offsets[:-1]], np.arange(self.nodes))):
            reject("sparse_review_mapping")
        self._offsets = offsets - np.arange(self.nodes + 1, dtype="<u8")
        self._targets = np.delete(indices, offsets[:-1].astype(np.intp))
        self.links = len(self._targets)
        self._temperatures = fields["temperature"]
        self._times = fields["time"]

    def page(self, kind, offset=0, limit=PAGE_SIZE, sample=0):
        """Offsets and link endpoints are zero-based. An empty final page is valid."""
        if (kind not in ("nodes", "links") or type(offset) is not int or type(limit) is not int
                or type(sample) is not int or not 0 <= sample < len(self._times)
                or not 1 <= limit <= PAGE_SIZE):
            reject("sparse_review_query")
        total = self.nodes if kind == "nodes" else self.links
        if not 0 <= offset <= total:
            reject("sparse_review_query")
        end = min(offset + limit, total)
        section = slice(offset, end)
        if kind == "nodes":
            columns = dict(id=[str(uuid.UUID(bytes=bytes(row))) for row in self._ids[section]],
                           position_m=self._vertices[section].tolist(),
                           temperature_K=self._temperatures[sample, section].tolist(),
                           first_link=self._offsets[section].tolist(),
                           link_count=(self._offsets[offset+1:end+1] - self._offsets[section]).tolist())
        else:
            _, np = libraries()
            sources = self._offsets.searchsorted(np.arange(offset, end, dtype="<u8"), side="right") - 1
            columns = dict(source=sources.tolist(), target=self._targets[section].tolist())
        return dict(semantic_hash=self.semantic_hash, kind=kind, time_s=float(self._times[sample]),
                    total=total, offset=offset, next_offset=end if end < total else None, columns=columns)

    def pages(self, kind, limit=PAGE_SIZE, sample=0):
        offset = 0
        while offset is not None:
            page = self.page(kind, offset, limit, sample)
            yield page
            offset = page["next_offset"]
