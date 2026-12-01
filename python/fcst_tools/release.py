# SPDX-License-Identifier: MIT OR Apache-2.0
"""Windows portable release assets, exact-byte verification and installation."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import stat
import struct
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .privacy import POLICY_PATH, Scanner


CANDIDATE = re.compile(r"[0-9a-f]{40}")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
ASSETS = ("fcst-engine-win-x64.zip", "fcst-workbench-win-x64.zip", "fcst-source.zip")
INSTALL = dict(zip(("engine", "workbench"), ASSETS[:2]))
NATIVE = "bin/fcst-worker.exe"
MAX_MEMBER = 16 * 1024**2
MAX_ARCHIVE = 64 * 1024**2
# MSVC linker section labels vary by toolchain. Reject resource, debug and
# compiler directive sections independently of the linker label spellings.
PE_FORBIDDEN = (b".rsrc", b".debug", b".zdebug", b".stab", b".drectve")


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(raw):
    return sha256(raw).hexdigest()


def files_in_zip(raw):
    """Reject ambiguous Windows names, links and unbounded expansion before extraction."""
    if len(raw) > MAX_ARCHIVE:
        raise ValueError("release_archive_size")
    files = {}
    names = set()
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 10_000 or sum(item.file_size for item in entries) > MAX_ARCHIVE:
            raise ValueError("release_archive_size")
        for item in entries:
            name = item.filename.rstrip("/")
            path = PurePosixPath(name)
            mode = stat.S_IFMT(item.external_attr >> 16)
            if (item.orig_filename != item.filename or not name or path.as_posix() != name or path.is_absolute()
                    or any(not re.fullmatch(r"[A-Za-z0-9_.+-]+", part)
                           or part in {".", ".."} or part.endswith(".")
                           or re.fullmatch(r"(?i)(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", part)
                           for part in path.parts)
                    or name.casefold() in names or item.flag_bits & 1
                    or item.file_size > MAX_MEMBER
                    or mode not in {0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG}):
                raise ValueError("release_archive_entry")
            names.add(name.casefold())
            if not item.is_dir():
                files[name] = archive.read(item)
    # ZIP paths must round trip on a case-insensitive filesystem, including
    # implicit directories that have no central-directory entry.
    path_kinds = {}
    for name in files:
        path = PurePosixPath(name)
        for part in (path, *path.parents):
            key = part.as_posix().casefold()
            value = (part.as_posix(), part == path)
            if path_kinds.setdefault(key, value) != value:
                raise ValueError("release_archive_entry")
    return files


def zip_files(files):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, raw in sorted(files.items()):
            entry = ZipInfo(name)
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(entry, raw, compress_type=ZIP_DEFLATED, compresslevel=9)
    return stream.getvalue()


def inspect_worker(raw, scanner):
    """Inspect only the reproducible x64 release PE accepted by the release builder."""
    if len(raw) > MAX_MEMBER or len(raw) < 512 or raw[:2] != b"MZ":
        raise ValueError("release_pe_header")
    offset, = struct.unpack_from("<I", raw, 60)
    if offset > len(raw) - 264 or raw[offset:offset + 4] != b"PE\0\0":
        raise ValueError("release_pe_header")
    machine, count, _, symbols, symbol_count, optional_size, flags = struct.unpack_from(
        "<HHIIIHH", raw, offset + 4)
    optional = offset + 24
    table = optional + optional_size
    if (machine != 0x8664 or not 1 <= count <= 16 or symbols or symbol_count
            or optional_size != 240 or table + 40 * count > len(raw)
            or not flags & 2 or flags & 0x2000
            or struct.unpack_from("<H", raw, optional)[0] != 0x20B
            or struct.unpack_from("<I", raw, optional + 108)[0] != 16):
        raise ValueError("release_pe_header")
    directories = [struct.unpack_from("<II", raw, optional + 112 + 8 * i) for i in range(16)]
    if any(directories[i] != (0, 0) for i in (2, 4, 14)):
        raise ValueError("release_pe_metadata")
    sections = []
    for index in range(count):
        entry = table + 40 * index
        name, virtual_size, address, size, start = struct.unpack_from("<8sIIII", raw, entry)
        label = name.rstrip(b"\0")
        if (not re.fullmatch(rb"[._A-Za-z][._A-Za-z0-9$]{0,7}", label)
                or label.lower().startswith(PE_FORBIDDEN)):
            raise ValueError("release_pe_section")
        if size and (start < table + 40 * count or start + size > len(raw)):
            raise ValueError("release_pe_section_bounds")
        sections.append((address, min(size, virtual_size), start, start + size))
    regions = sorted((start, end) for _, _, start, end in sections if start != end)
    if not regions or regions[-1][1] != len(raw) or any(a[1] > b[0] for a, b in zip(regions, regions[1:])):
        raise ValueError("release_pe_overlay")
    debug_address, debug_size = directories[6]
    if debug_address or debug_size:
        location = next((start + debug_address - address for address, size, start, _ in sections
                         if address <= debug_address and debug_address + debug_size <= address + size), None)
        if location is None or debug_size not in {28, 56, 84}:
            raise ValueError("release_pe_debug")
        kinds = set()
        for entry in range(location, location + debug_size, 28):
            _, _, _, _, kind, size, address, pointer = struct.unpack_from("<IIHHIIII", raw, entry)
            if (kind in kinds or kind not in {13, 16, 20}
                    or kind == 16 and size not in {0, 36}
                    or kind == 13 and (not 4 <= size <= 16_384 or raw[pointer:pointer + 4] not in {b"LTCG", b"\0" * 4})
                    or kind == 20 and (size != 4 or raw[pointer + 1:pointer + 4] != b"\0" * 3)
                    or size and not any(base <= address and pointer == start + address - base
                                        and pointer + size <= min(end, start + capacity)
                                        for base, capacity, start, end in sections)):
                raise ValueError("release_pe_debug")
            kinds.add(kind)
        if 16 not in kinds:
            raise ValueError("release_pe_debug")
    else:
        raise ValueError("release_pe_debug")
    for pattern, encoding in ((rb"[ -~]{4,}", "ascii"), (rb"(?:[ -~]\x00){4,}", "utf-16le")):
        for match in re.finditer(pattern, raw):
            scanner.text(match[0].decode(encoding), NATIVE)
    return digest(raw)


def asset_manifest(candidate, version, assets):
    if (not CANDIDATE.fullmatch(candidate) or not VERSION.fullmatch(version)
            or set(assets) != set(ASSETS)):
        raise ValueError("release_manifest_identity")
    return {"schema_version": 1, "candidate": candidate, "version": version, "platform": "windows-x86_64",
            "assets": {name: digest(raw) for name, raw in sorted(assets.items())}}


def read_assets(directory):
    assets = {name: (directory / name).read_bytes() for name in ASSETS}
    raw = (directory / "release-manifest.json").read_bytes()
    manifest = json.loads(raw)
    if (manifest != asset_manifest(manifest.get("candidate", ""), manifest.get("version", ""), assets)
            or raw != encoded(manifest)):
        raise ValueError("release_manifest_mismatch")
    return manifest, assets


def clear_assets(manifest, assets, *, expected_worker):
    """Bind the binary exception to a byte-identical independent build."""
    scanner = Scanner(json.loads(POLICY_PATH.read_bytes()))
    scanner.scan("release-manifest.json", encoded(manifest))
    for name, raw in assets.items():
        contents = files_in_zip(raw)
        if zip_files(contents) != raw:
            raise ValueError("release_archive_metadata")
        if name != INSTALL["engine"]:
            scanner.scan(name, raw)
            continue
        actual = contents.pop(NATIVE)
        if actual != expected_worker:
            raise ValueError("release_reproducibility")
        inspect_worker(actual, scanner)
        for path, data in contents.items():
            scanner.scan(path, data)
    if scanner.findings:
        raise ValueError("release_publication_clearance")
    return {"schema_version": 1, "policy_sha256": scanner.report()["policy_sha256"],
            "manifest_sha256": digest(encoded(manifest)), "assets": manifest["assets"],
            "native_sha256": digest(expected_worker), "status": "passed"}


def installed_matches(destination, files):
    observed = {}
    for item in destination.rglob("*"):
        information = item.lstat()
        if item.is_symlink() or getattr(information, "st_file_attributes", 0) & 0x400:
            raise ValueError("release_install_link")
        if item.is_file():
            observed[item.relative_to(destination).as_posix()] = item.read_bytes()
    return observed == files


def install_archive(raw, destination):
    """Publish the portable directory atomically after verifying each staged byte."""
    contents = files_in_zip(raw)
    destination = Path(destination)
    if destination.exists() or destination.is_symlink() or not contents:
        raise ValueError("release_install_destination")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="stage-", dir=destination.parent) as temporary:
        staging = Path(temporary) / "payload"
        for name, data in contents.items():
            target = staging / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if not installed_matches(staging, contents):
            raise ValueError("release_install_mismatch")
        staging.rename(destination)
