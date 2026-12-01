# SPDX-License-Identifier: MIT OR Apache-2.0
from io import BytesIO
import json
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZipInfo

from fcst_tools.release import (ASSETS, asset_manifest, encoded, files_in_zip,
                                install_archive, read_assets, zip_files)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from release_candidate import lifecycle


class ReleaseTests(unittest.TestCase):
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
