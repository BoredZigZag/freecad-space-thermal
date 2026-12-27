# SPDX-License-Identifier: MIT OR Apache-2.0
"""Run a saved portable case with the local owned worker."""
import os
from pathlib import Path
import subprocess
from hashlib import sha256
from tempfile import TemporaryDirectory, TemporaryFile

from fcst_app.persistence import document, reject, save_package
from fcst_app.radiation_case import read_case_mission
from fcst_contracts import MAX_BYTES, MAX_MODEL_BYTES, loads
from fcst_host import review


def execute_document(worker, flag, raw, env, limit):
    """Keep pipe buffers and captured diagnostics independent of document size."""
    from fcst_app.bulk import blocks, read_member
    with TemporaryFile() as source, TemporaryFile() as output, TemporaryFile() as errors:
        for block in blocks(raw):
            source.write(block)
        source.seek(0)
        result = subprocess.run([str(worker), flag], stdin=source, stdout=output, stderr=errors,
                                env=env, timeout=120)
        size = os.fstat(output.fileno()).st_size
        if os.fstat(errors.fileno()).st_size or size > limit:
            reject("worker_output_limit")
        output.seek(0)
        result.stdout = read_member(output, size)
        return result


def solve_case(package, case_id, worker, *, output=None):
    from fcst_app import sparse
    if not any(e['kind'] == 'case' and e['id'] == case_id for e in package.model['entities']):
        reject('unknown_case')
    worker = Path(worker).resolve()
    network = None
    if sparse.mesh(package.model):
        network = sparse.Network(package.model, package.files.__getitem__)
        flag, raw = sparse.FLAG, network.request(case_id)
        worker_hash = sha256(worker.read_bytes()).hexdigest()
        limit = MAX_BYTES
    else:
        if output is not None:
            reject("sparse_output_only")
        flag, payload = review.request(package.model, review.DEFAULT_SETTINGS, case_id,
                                       read_mesh=package.files.__getitem__,
                                       mission=read_case_mission(package.manifest, package.model, case_id, package.files.__getitem__))
        raw = document(payload)
        limit = MAX_MODEL_BYTES
        if len(raw) > limit:
            reject("input_limit")
    env = {key: os.environ[key] for key in ('SystemRoot', 'WINDIR') if key in os.environ}
    env.update(PATH=str(worker.parent), OMP_NUM_THREADS='1')
    try:
        process = execute_document(worker, flag, raw, env, limit)
    except subprocess.TimeoutExpired:
        reject('worker_timeout')
    if process.returncode or process.stderr:
        reject('native_solve_failed')
    if network is not None:
        if sha256(worker.read_bytes()).hexdigest() != worker_hash:
            reject("worker_changed")
        if output is not None:
            from fcst_app.store import ProjectStore
            with TemporaryDirectory() as folder, ProjectStore.create(Path(folder)/"project.db", package=package) as store:
                network.attach(store, process.stdout, worker_hash)
                save_package(store.export_package(), output)
        else:
            network.accept(process.stdout)
        return dict(status="passed", case_id=case_id, semantic_hash=network.identity, worker_sha256=worker_hash,
                    nodes=network.nodes, links=network.links, minimum_K=float(network.temperatures.min()),
                    maximum_K=float(network.temperatures.max()), saved=output is not None)
    return review.validate_result(loads(process.stdout, max_bytes=limit), package.model)['native']
