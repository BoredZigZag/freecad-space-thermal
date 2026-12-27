# SPDX-License-Identifier: MIT OR Apache-2.0
"""Run a saved portable case with the local owned worker."""
import os
from pathlib import Path
import subprocess
from hashlib import sha256
from tempfile import TemporaryDirectory

from fcst_app.persistence import encode, reject, save_package
from fcst_app.radiation_case import read_case_mission
from fcst_contracts import MAX_BYTES, MAX_MODEL_BYTES, loads
from fcst_host import review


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
    else:
        if output is not None:
            reject("sparse_output_only")
        flag, payload = review.request(package.model, review.DEFAULT_SETTINGS, case_id,
                                       read_mesh=package.files.__getitem__,
                                       mission=read_case_mission(package.manifest, package.model, case_id, package.files.__getitem__))
        raw = encode(payload)
        limit = MAX_MODEL_BYTES if flag in ("--thermal-steady", "--thermal-transient") else MAX_BYTES
        if len(raw) > limit:
            reject("input_limit")
    env = {key: os.environ[key] for key in ('SystemRoot', 'WINDIR') if key in os.environ}
    env.update(PATH=str(worker.parent), OMP_NUM_THREADS='1')
    try:
        process = subprocess.run([str(worker), flag], input=raw, capture_output=True,
                                 env=env, timeout=120)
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
