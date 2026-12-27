# SPDX-License-Identifier: MIT OR Apache-2.0
from io import BytesIO
import json
from pathlib import Path
import stat
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZipInfo

from fcst_tools.release import (ASSETS, INSTALL, NATIVE, asset_manifest, digest, encoded, files_in_zip,
                                install_archive, read_assets, zip_files)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from release_candidate import lifecycle


class ReleaseTests(unittest.TestCase):
    def test_streamed_json_tokens_and_guardrails(self):
        from fcst_contracts import ContractError, loads_model, loads
        from fcst_contracts.streaming import BLOCK, TOKEN_LIMIT

        class Fragments(BytesIO):
            def read(self, size=-1):
                if not 0 < size <= BLOCK:
                    raise AssertionError("unbounded read")
                return super().read(min(size, 3))

        raw = b'{"k":[true,false,null,1.23e-2,-4,"abc\\\\d","\x5cuD83D\x5cuDE80","\xc2\xb5"]}'
        for prefix in range(3):
            self.assertEqual(loads_model(Fragments(b" "*prefix + raw)), loads(raw))
        for bad in (b'{"k":1,"\\u006b":2}', b'[4,]', b'[true]false', b'"\\udfff"', b'"\xc0\x80"',
                    b'1e-999', b'1e400', b'01', b'1.', b'{"k":}', b'['*65 + b'0' + b']'*65):
            with self.assertRaises(ContractError):
                loads_model(Fragments(bad))
        with self.assertRaises(ContractError):
            loads_model(BytesIO(b'"' + b'x'*(TOKEN_LIMIT+1) + b'"'))
        with self.assertRaises(ContractError):
            loads(BytesIO(b'{}' + b' '*(1 << 20)))

    def test_streamed_artifact_archive_and_sqlite_integrity(self):
        from fcst_app import bulk
        from fcst_app.persistence import Limits, Package, PersistenceError, save_package
        from fcst_app.store import ProjectStore
        from fcst_host.review import new_model, uid
        self.assertEqual((Limits.item_bytes, Limits.total_bytes), (1 << 30, 5 << 30))
        with TemporaryDirectory() as folder:
            path = Path(folder)/"large.fcst"
            name = "sources/model.bin"
            raw = bytes(bulk.INLINE) + b"end"
            package = Package.create(new_model(), [(uid(15), "source_original", name, raw, [])])
            save_package(package, path)
            opened = Package.open(path)
            self.assertIsInstance(opened.files[name], bulk.Mapped)
            self.assertEqual(opened.files[name], raw)
            with ProjectStore.create(Path(folder)/"project.db", package=opened) as store:
                self.assertEqual(store.export_package().files[name], raw)
                store.save(path)
                self.assertEqual(Package.open(path).files[name], raw)
                self.assertEqual(Package.open(path.with_name("large.fcst.previous")).files[name], raw)
                store.db.execute("UPDATE bulk_parts SET data=? WHERE seq=8", (b"bad",))
                with self.assertRaisesRegex(PersistenceError, "artifact_integrity"):
                    store.export_package()
            with self.assertRaisesRegex(PersistenceError, "package_limit"):
                Package.open(path, limits=Limits(total_bytes=len(raw)))

    def test_model_json_limit_and_edit_history(self):
        from fcst_contracts import ContractError, MAX_BYTES, MAX_MODEL_BYTES, inspect, loads, loads_model
        from fcst_app.persistence import Package, encode, semantic_hash
        from fcst_app.store import ProjectStore
        from fcst_host import review

        self.assertEqual((MAX_BYTES, MAX_MODEL_BYTES), (1048576, 1073741824))
        model = review.example_model()
        raw = encode(model).ljust(16 * MAX_BYTES)
        self.assertEqual(inspect("model", raw)["status"], "passed")
        self.assertEqual(inspect("model", raw + b" ")["status"], "passed")
        self.assertEqual(loads(b"{}".ljust(MAX_BYTES)), {})
        with self.assertRaises(ContractError):
            loads(b"{}".ljust(MAX_BYTES+1))
        with self.assertRaises(ContractError):
            loads_model(b'{"k":0,"k":1}'.ljust(MAX_BYTES+1))

        model["assumptions"] = [f"{i:04d}" + "x"*252 for i in range(4100)]
        self.assertGreater(len(encode(model)), MAX_BYTES)
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            with ProjectStore.create(folder/"original.db", model) as store:
                link = next(e for e in model["entities"] if e["kind"] == "conductor")
                link["conductance"]["value"] = 5
                review.change(store, link, expected_revision=0)
                current = store.snapshot()
                result = dict(status="passed", model_hash=semantic_hash(current), energy_defect_W=0,
                              internal_exchange_defect_W=0, backend=dict(execution_mode="fcst_native",
                              external_reference=False), nodes=[dict(node_id=e["id"], temperature_K=298,
                              boundary_power_W=0) for e in current["entities"] if e["kind"] == "node"])
                result_id = review.attach_result(store, result, current, {"model": current}, "a"*64)
                store.save(folder/"edited.fcst")
            with ProjectStore.create(folder/"reopened.db", package=Package.open(folder/"edited.fcst")) as store:
                self.assertEqual(store.snapshot(), current)
                self.assertEqual(store.state()["history"][0]["before"]["revision"], 0)
                self.assertFalse(review.query_result(store, result_id)["historical"])

    def test_sparse_network_input_boundaries(self):
        from fcst_app import sparse
        from fcst_app.persistence import PersistenceError
        from fcst_contracts import MAX_BYTES
        self.assertEqual(MAX_BYTES, 1048576)
        nodes = [[0, 0, 0, 0, 1, 300], [1, 0, 0, 5, 0, 0]]
        for links in ([[1, 0, 1]], [[0, 1, 1]]*2, [[0, 2, 1]], [[0, 1, 0]],
                      [[0, 0.5, 1]], [[0, 1, float("nan")]]):
            with self.assertRaises(PersistenceError):
                sparse.create(nodes, links)
        for n, m in [(100001, 0), (2, 1000001), (0, 0)]:
            with self.assertRaisesRegex(PersistenceError, "sparse_size"):
                sparse.create(range(n), range(m))
        package = sparse.create(nodes, [[0, 1, 2]])
        view = sparse.Network(package.model, package.files.__getitem__)
        for raw in (view.raw[:-1], view.raw+b"!", b"!" + view.raw[1:]):
            with self.assertRaises(PersistenceError):
                sparse.decode(raw)
        self.assertEqual(view.page("nodes")["columns"]["link_count"], [1, 0])
        self.assertEqual(view.page("nodes", 1, 1)["columns"]["first_link"], [1])
        with self.assertRaises(PersistenceError):
            view.page("links", limit=1025)
        with self.assertRaises(PersistenceError):
            view.request("wrong-case")
        floating = sparse.create([nodes[0], [1, 0, 0, 0, 0, 0]], [])
        with self.assertRaisesRegex(PersistenceError, "sparse_unanchored"):
            sparse.Network(floating.model, floating.files.__getitem__).accept(struct.pack("<8sdd", b"FCSTSOL1", 300, 0))

    def test_sparse_network_result_and_revision(self):
        from fcst_app import sparse
        from fcst_app.persistence import PersistenceError
        from fcst_app.store import ProjectStore
        package = sparse.create([[0, 0, 0, 0, 1, 300], [1, 0, 0, 5, 0, 0]], [[0, 1, 2]])
        view = sparse.Network(package.model, package.files.__getitem__)
        raw = struct.pack("<8sdd", b"FCSTSOL1", 305, 307.5)
        with TemporaryDirectory() as folder, ProjectStore.create(Path(folder)/"project.db", package=package) as store:
            for invalid in (raw[:-1], raw+b"!", b"!" + raw[1:], raw[:16] + struct.pack("<d", float("nan")),
                            raw[:16] + struct.pack("<d", 306)):
                with self.assertRaises(PersistenceError):
                    view.attach(store, invalid, "a"*64)
                self.assertIsNone(view.temperatures)
            view.attach(store, raw, "a"*64)
            view.attach(store, raw, "a"*64)
            self.assertEqual(len(store.state()["derived"]), 1)
            self.assertEqual(view.page("nodes")["columns"]["temperature_K"], [305, 307.5])
            for field, index, value in [("power_W", 2, 1), ("sink_W_K", 0, -1), ("conductance_W_K", 0, 0)]:
                with self.assertRaises(PersistenceError):
                    sparse.apply(store, 0, field, index, value)
            sparse.apply(store, 0, "power_W", 1, 10)
            self.assertTrue(store.state()["derived"][0]["stale"])
            stale = sparse.Network(package.model, package.files.__getitem__)
            with self.assertRaisesRegex(PersistenceError, "stale_result"):
                stale.attach(store, raw, "a"*64)
            self.assertIsNone(stale.temperatures)
            with self.assertRaisesRegex(PersistenceError, "stale_revision"):
                sparse.apply(store, 0, "power_W", 1, 5)
            saved = store.export_package()
            changed = sparse.Network(saved.model, saved.files.__getitem__).restore(saved.files)
            self.assertIsNone(changed.temperatures)
            self.assertEqual(changed.rows[1, 3], 10)

    def test_subdivision_evidence_binds_both_windows_profiles(self):
        from check_release_gate import ROOT, SUBDIVISION, load, subdivision_receipts
        with TemporaryDirectory() as folder:
            root = Path(folder)
            candidate = "1" * 40
            for i, preset in enumerate(("windows-debug", "windows-release")):
                build = root / preset
                build.mkdir()
                worker = str(i) * 64
                (build / "verification.json").write_bytes(encoded(dict(candidate=candidate, preset=preset)))
                (build / "thermal.json").write_bytes(encoded({"binary_sha256": {"worker": worker}}))
                for name in SUBDIVISION:
                    required = load(ROOT / "ci" / (name + "-acceptance.json"))["required_cases"]
                    report = dict(candidate=candidate, worker_sha256=worker,
                                  cases=[dict(id=case, status="passed") for case in required])
                    (build / (name + ".json")).write_bytes(encoded(report))
            receipts = subdivision_receipts(root, candidate)
            self.assertIn("SUB-3a", receipts["windows-release"]["host"]["cases"])
            self.assertIn("SUB-3b", receipts["windows-debug"]["discretization"]["cases"])
            for preset, name in [("windows-debug", "host"), ("windows-release", "discretization")]:
                path = root / preset / (name + ".json")
                original = load(path)
                for mutation in [dict(candidate="2"*40), dict(worker_sha256="3"*64),
                                 dict(cases=[r for r in original["cases"] if r["id"] != SUBDIVISION[name][0]])]:
                    path.write_bytes(encoded(original | mutation))
                    with self.assertRaisesRegex(ValueError, "release_subdivision_evidence"):
                        subdivision_receipts(root, candidate)
                path.write_bytes(encoded(original))

    def test_sparse_review_pages_and_stale_field(self):
        from fcst_app.arrays import libraries
        from fcst_app.persistence import Package, PersistenceError
        from fcst_app.sparse_review import FIELD, MESH, SparseReview
        from fcst_host.review import uid
        from release_review import project
        _, np = libraries()
        ids = np.zeros((3, 16), dtype="u1")
        ids[:, 6], ids[:, 8], ids[:, 15] = 64, 128, [16, 17, 18]
        offsets = np.array([0, 3, 4, 6], dtype="<u8")
        indices = np.array([0, 1, 2, 1, 2, 1], dtype="<u8")
        model = project(ids, offsets, indices, [300, 310, 320])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "review.fcst"
            path.write_bytes(model.zip_bytes())
            view = SparseReview(path)
            pages = list(view.pages("nodes", 2))
            self.assertEqual([p["next_offset"] for p in pages], [2, None])
            self.assertEqual(pages[0]["columns"]["link_count"], [2, 0])
            self.assertEqual(pages[1]["columns"]["temperature_K"], [320])
            self.assertEqual(view.page("links", 1, 2)["columns"], {"source": [0, 2], "target": [2, 1]})
            self.assertEqual(view.page("links", 3)["columns"]["target"], [])
            for args in [("nodes", -1), ("nodes", 4), ("links", 0, 0), ("nodes", 0, 1025),
                         ("links", True), ("nodes", 0, 1, 1), ("unknown", 0)]:
                with self.assertRaisesRegex(PersistenceError, "sparse_review_query"):
                    view.page(*args)
            changed = dict(model.model, assumptions=["changed"])
            stale = Package.create(changed, [(uid(4), "mesh", MESH, model.files[MESH], []),
                                             (uid(5), "result", FIELD, model.files[FIELD], [uid(4)])])
            path.write_bytes(stale.zip_bytes())
            with self.assertRaisesRegex(PersistenceError, "sparse_review_stale"):
                SparseReview(path)
            indices[3] = 0
            path.write_bytes(project(ids, offsets, indices, [300, 310, 320]).zip_bytes())
            with self.assertRaisesRegex(PersistenceError, "sparse_review_mapping"):
                SparseReview(path)

    def test_performance_requires_complete_review_and_reference_identity(self):
        from check_release_gate import POLICY, ROOT, load, performance_holds
        policy = load(POLICY)
        candidate, worker = "a" * 40, "b" * 64
        reference = load(ROOT / policy["reference_hardware"])["hardware"]
        data = dict(schema_version=4, candidate=candidate, worker_sha256=worker, subject_sha256="c"*64,
                    capacity=dict(model=1<<30, member=1<<30, package=5<<30, message=1<<20,
                                  roundtrip_bytes=(1<<30)+1024, peak_commit_bytes=512<<20),
                    application=dict(worker_sha256=worker, input_bytes=20800016, revision=1,
                                     input_sha256=policy["network_sha256"], maximum_error_K=1e-8,
                                     solve_seconds=60, inspection_seconds=5, paging_seconds=1),
                    workload_sha256=digest((ROOT / "engine/tests/release_subject.cpp").read_bytes()),
                    reference_hardware=True, hardware_sha256=digest(encoded(reference)),
                    application_peak_commit_bytes=100, application_inspection=5, large_application_paging=1,
                    ui_acknowledgement_seconds=1,
                    sparse=dict(candidate=candidate, configuration="Release", nodes=100000, links=1000000,
                                nonzeros=2100000, maximum_error_K=1e-8, solve_seconds=60,
                                peak_worker_commit_bytes=16*1024**3),
                    review=dict(nodes=100000, links=1000000, page_size=1024, pages={"nodes":98,"links":977},
                                topology_sha256=policy["topology_sha256"], project_sha256="d"*64, field_sha256="e"*64))
        self.assertEqual(performance_holds(data, candidate, worker, policy), [])
        held = dict(data, hardware_sha256="0"*64, application_inspection=5.01,
                    large_application_paging=float("nan"), ui_acknowledgement_seconds=True)
        self.assertEqual(performance_holds(held, candidate, worker, policy),
                         ["reference_hardware", "inspection", "ui_acknowledgement", "large_application_paging"])
        for change in [dict(sparse=dict(data["sparse"], candidate="c"*40)),
                       dict(capacity={}), dict(capacity=dict(data["capacity"], model=16<<20)),
                       dict(capacity=dict(data["capacity"], peak_commit_bytes=(512<<20)+1)),
                       dict(application={}),
                       dict(application=dict(data["application"], worker_sha256="d"*64)),
                       dict(application=dict(data["application"], maximum_error_K=2e-8)),
                       dict(review=dict(data["review"], pages={"nodes":98,"links":976})),
                       dict(review=dict(data["review"], topology_sha256="0"*64)),
                       dict(sparse=dict(data["sparse"], maximum_error_K=2e-8))]:
            with self.assertRaises(ValueError):
                performance_holds(data | change, candidate, worker, policy)

    def test_rollback_requires_matching_assets_and_disconnection(self):
        from check_release_gate import check_rollback
        with TemporaryDirectory() as folder:
            root = Path(folder)
            assets = {name: zip_files({NATIVE: b"prior"}) for name in ASSETS}
            prior = asset_manifest("1"*40, "0.1.0", assets)
            for name, raw in assets.items():
                (root / name).write_bytes(raw)
            (root / "release-manifest.json").write_bytes(encoded(prior))
            checks = [dict(phase=phase, status="passed", worker_sha256=digest(b"prior"),
                           workbench_sha256=prior["assets"][INSTALL["workbench"]])
                      for phase in ("before", "restored")]
            receipt = dict(schema_version=2, previous_candidate=prior["candidate"], previous_assets=prior["assets"],
                           status="passed", network="no_up_adapter_before_or_after", prior_checks=checks)
            check_rollback(receipt, root, "2"*40)
            for change in [dict(status="rehearsed"), dict(network="unchecked"), dict(prior_checks=checks[:1]),
                           dict(previous_assets=dict.fromkeys(ASSETS, "0"*64)), dict(previous_candidate="2"*40)]:
                with self.assertRaisesRegex(ValueError, "release_rollback_binding"):
                    check_rollback(receipt | change, root, "2"*40)

    def test_archive_rejects_ambiguous_windows_entries(self):
        for names in (("../x",), ("a/x", "A/y"), ("a", "a/x"), ("folder/NUL.txt",),
                      ("folder:stream",), ("folder/word. ",)):
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, "release_archive_entry"):
                files_in_zip(zip_files({name: b"payload" for name in names}))
        raw = zip_files({"abs/file": b"payload"}).replace(b"abs/file", b"abs\\file")
        with self.assertRaisesRegex(ValueError, "release_archive_entry"):
            files_in_zip(raw)
        archive = BytesIO()
        with ZipFile(archive, "w") as zipped:
            link = ZipInfo("link")
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            zipped.writestr(link, "target")
        with self.assertRaisesRegex(ValueError, "release_archive_entry"):
            files_in_zip(archive.getvalue())

    def test_manifest_rejects_changed_bytes_and_noncanonical_metadata(self):
        assets = {name: zip_files({"LICENSE": b"example fixture"}) for name in ASSETS}
        manifest = asset_manifest("1" * 40, "1.0.0", assets)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name, data in assets.items():
                (root / name).write_bytes(data)
            receipt = root / "release-manifest.json"
            receipt.write_bytes(encoded(manifest))
            self.assertEqual(read_assets(root), (manifest, assets))
            receipt.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "release_manifest_mismatch"):
                read_assets(root)
            receipt.write_bytes(encoded(manifest))
            (root / ASSETS[1]).write_bytes(assets[ASSETS[1]] + b"changed")
            with self.assertRaisesRegex(ValueError, "release_manifest_mismatch"):
                read_assets(root)

    def test_portable_install_refuses_to_replace_existing_directory(self):
        with TemporaryDirectory() as folder:
            active = Path(folder) / "active"
            install_archive(zip_files({"FCST/Init.py": b"first"}), active)
            with self.assertRaisesRegex(ValueError, "release_install_destination"):
                install_archive(zip_files({"FCST/Init.py": b"second"}), active)
            self.assertEqual((active / "FCST/Init.py").read_bytes(), b"first")
            self.assertEqual([path.name for path in Path(folder).iterdir()], ["active"])

    def test_failed_upgrade_restores_exact_previous_install(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            prior = zip_files({"profile.json": b"old"})
            candidate = zip_files({"profile.json": b"new"})

            def fail(active):
                self.assertEqual((active / "profile.json").read_bytes(), b"new")
                raise ValueError("candidate_failure")

            def check_prior(active):
                self.assertEqual((active / "profile.json").read_bytes(), b"old")

            with self.assertRaisesRegex(ValueError, "candidate_failure"):
                lifecycle(candidate, root, fail, prior=prior, check_prior=check_prior)
            check_prior(root / "active")
            self.assertFalse((root / "rollback").exists())

    def test_successful_upgrade_exercises_both_installations_and_uninstalls(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            original = zip_files({"profile.json": b"prior"})
            candidate = zip_files({"profile.json": b"candidate"})
            observed = []

            def exercise(active):
                observed.append((active / "profile.json").read_bytes())
                return "checked"

            self.assertEqual(lifecycle(candidate, root, exercise, prior=original,
                                       check_prior=exercise), "checked")
            self.assertEqual(observed, [b"prior", b"candidate", b"prior"])
            self.assertEqual(list(root.iterdir()), [])
