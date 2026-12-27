# SPDX-License-Identifier: MIT OR Apache-2.0
"""Exercise real byte boundaries with fixed-size buffers and owned inputs."""
from hashlib import sha256
import json
import mmap
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"python"))
from fcst_app import bulk
from fcst_app.persistence import Limits, Package, PersistenceError, _check_members, encode
from fcst_contracts import ContractError, MAX_BYTES, MAX_MODEL_BYTES, loads_model
from fcst_host.review import new_model


def json_boundaries(worker):
    def exercise(args, source, accepted):
        source.seek(0)
        result = subprocess.run([str(worker), *args], stdin=source, cwd=worker.parent,
                                capture_output=True, timeout=120)
        data = json.loads(result.stdout)
        if (result.stderr or result.returncode != (0 if accepted else 1)
                or data.get("status") != ("passed" if accepted else "failed")
                or not accepted and data.get("code") != "invalid_json"):
            raise ValueError("release_capacity_limit")
        return data

    fixtures = ROOT / "tests/fixtures"
    network = json.loads((fixtures/"thermal/material-network.json").read_bytes())
    transient = dict(thermal_input=json.loads((fixtures/"thermal/transient-single.json").read_bytes()),
                     transient=dict(start=0, end=2, output_times=[0, 1, 2],
                                    absolute_temperature_tolerance=1e-5, relative_temperature_tolerance=0))
    operation = (fixtures/"contracts/operation-nested-expression.json").read_bytes()
    # Split a Unicode escape across a native refill and check exact source hashing.
    with TemporaryFile() as source:
        escaped = encode(dict(network["model"], assumptions=["split"])).replace(b'"split"', b'"\\u00b5"')
        source.write(b" " * (65535-escaped.index(b"\\u00b5")) + escaped)
        exercise(("--contract", "model"), source, True)
        source.seek(0)
        source.write(b'"' + b'\\n' * (MAX_BYTES // 2) + b'x"')
        source.truncate()
        exercise(("--contract", "model"), source, False)
        for mode, name in (("steady", "steady"), ("evaluate", "plates")):
            raw = (fixtures/"radiation"/(name+".json")).read_bytes().ljust(MAX_BYTES+1)
            source.seek(0)
            source.write(raw)
            source.truncate()
            if exercise(("--radiation-"+mode,), source, True)["input_sha256"] != sha256(raw).hexdigest():
                raise ValueError("release_solver_digest")
    # Reuse one private file. Only the prefix changes between valid requests.
    with TemporaryFile() as source:
        block = b" " * bulk.BLOCK
        for _ in range(MAX_MODEL_BYTES // len(block)):
            source.write(block)
        for args, raw in [(("--contract", "model"), encode(network["model"])),
                          (("--thermal-prepare",), encode(network)),
                          (("--thermal-steady",), encode(network)),
                          (("--thermal-transient",), encode(transient)),
                          (("--contract", "operation"), operation)]:
            limit = MAX_BYTES if args[-1] == "operation" else MAX_MODEL_BYTES
            source.seek(0)
            source.write(raw.ljust(len(block)))
            source.truncate(limit)
            exercise(args, source, True)
            if args[-1] == "model":
                source.seek(0)
                if loads_model(source) != network["model"]:
                    raise ValueError("release_model_reader")
            source.seek(limit)
            source.write(b" ")
            exercise(args, source, False)
            if args[-1] == "model":
                source.seek(0)
                try:
                    loads_model(source)
                except ContractError:
                    continue
                raise ValueError("release_model_reader")


def archive_boundaries(full=False):
    limits = Limits()
    if (limits.item_bytes, limits.total_bytes) != (1 << 30, 5 << 30):
        raise ValueError("release_package_limits")
    with TemporaryDirectory() as directory, TemporaryFile() as source:
        # Map one synthetic inert source. Independent member names share these
        # bytes only in the generator. Package accounting counts every member.
        source.truncate(limits.item_bytes)
        source.seek(-1, 2)
        source.write(b"!")
        source.flush()
        with bulk.Mapped(source.fileno(), limits.item_bytes, access=mmap.ACCESS_READ) as data:
            names = [f"sources/data-{i}.bin" for i in range(5)]
            files = dict.fromkeys(names, data)
            _check_members(files, limits)
            try:
                _check_members({**files, "extra": b"!"}, limits)
            except PersistenceError as e:
                if e.code != "package_limit":
                    raise
            else:
                raise ValueError("release_package_overflow")
            model = new_model()
            entries = [(str(UUID(int=(0x40008000000000000000 | (i+1)))), "source_original", name, data, [])
                       for i, name in enumerate(names[:4 if full else 1])]
            if full:
                # Account for the model and manifest inside the total budget.
                tail = memoryview(data)[:-4096]
                entries.append((str(UUID(int=0x40008000000000000006)), "source_original", names[-1], tail, []))
                probe = Package.create(model, entries)
                size = sum(map(len, probe.files.values())) + len(encode(probe.manifest))
                tail.release()
                del probe
                tail = memoryview(data)[:limits.item_bytes-4096+limits.total_bytes-size]
                entries[-1] = (*entries[-1][:3], tail, [])
            package = Package.create(model, entries)
            size = sum(map(len, package.files.values())) + len(encode(package.manifest))
            path = Path(directory)/"capacity.fcst"
            with path.open("wb") as stream:
                package.write_zip(stream)
            reopened = Package.open(path)
            if (reopened.manifest != package.manifest or reopened.files[names[0]][-1:] != b"!"
                    or full and size != limits.total_bytes):
                raise ValueError("release_package_roundtrip")
            if full:
                tail.release()
            del reopened, package, entries
        source.truncate(limits.item_bytes+1)
        with bulk.Mapped(source.fileno(), limits.item_bytes+1, access=mmap.ACCESS_READ) as over:
            try:
                _check_members({"source": over}, limits)
            except PersistenceError as e:
                if e.code == "package_limit":
                    return size
            raise ValueError("release_member_overflow")


if __name__ == "__main__":
    json_boundaries(Path(sys.argv[1]).resolve())
    measured = archive_boundaries("--full-archive" in sys.argv)
    print(json.dumps(dict(model=MAX_MODEL_BYTES, member=Limits.item_bytes, package=Limits.total_bytes,
                          message=MAX_BYTES, roundtrip_bytes=measured)))
