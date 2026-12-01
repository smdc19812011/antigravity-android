#!/usr/bin/env python3
"""Build the "toolchains" env layer: Termux packages + REA, baked into the APK.

Produces <out>/toolchains.tar.gz (paths relative to $PREFIX), <out>/toolchains.sha256
and <out>/toolchains-contents.txt. ToolchainInstaller.java applies the tarball to
$PREFIX on first launch and whenever its checksum changes (app updates), so the
tools are available to every chat and project without downloading anything.

Steps:
  1. read env/toolchains/packages.txt and the Termux aarch64 package index
  2. resolve the dependency closure, skipping packages already in the base
     bootstrap (unless a newer version is required)
  3. download every .deb and verify its SHA-256 against the index
  4. unpack data.tar into a staging prefix; absolute Termux symlinks become
     relative (TarExtractor rejects links that leave the prefix)
  5. recreate update-alternatives links (bin/java, bin/javac, ...) from each
     package's postinst, because the env's pkg never runs maintainer scripts
  6. add an Android SDK layout ($PREFIX/opt/android-sdk), REA and its JADX helper
  7. register packages in the env pkg database and write the tarball
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

TERMUX_PREFIX = "/data/data/com.termux/files/usr"
DATA_PREFIX = TERMUX_PREFIX.lstrip("/") + "/"
TRIM_PREFIXES = ("share/man/", "share/doc/", "share/info/", "libexec/installed-tests/")
ENV_DIR = Path(__file__).resolve().parent.parent
SDK_REL = "opt/android-sdk"


def log(msg: str) -> None:
    print(f"[toolchains] {msg}", flush=True)


def read_list(path: Path) -> list[str]:
    out = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.partition("#")[0].strip()
        if line:
            out.append(line)
    return out


def repo_mirrors() -> list[str]:
    conf = (ENV_DIR / "overlay/etc/pkg/repo.conf").read_text(encoding="utf-8")
    return re.findall(r'"(https://[^"]+)"', conf)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "agy-toolchains-builder"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def parse_stanzas(text: str) -> list[dict]:
    stanzas, cur, key = [], {}, None
    for line in text.splitlines():
        if not line.strip():
            if cur:
                stanzas.append(cur)
            cur, key = {}, None
        elif line[0] in " \t" and key:
            cur[key] += "\n" + line.strip()
        elif ":" in line:
            key, _, val = line.partition(":")
            key = key.strip()
            cur[key] = val.strip()
    if cur:
        stanzas.append(cur)
    return stanzas


def parse_deps(field: str) -> list[list[tuple[str, bool]]]:
    """'a (>= 1) | b, c' -> [[('a', True), ('b', False)], [('c', False)]]"""
    groups = []
    for group in filter(None, (g.strip() for g in field.split(","))):
        alts = []
        for alt in group.split("|"):
            alt = alt.strip()
            m = re.match(r"^([A-Za-z0-9+.\-_]+)(?::\w+)?\s*(\(.*\))?", alt)
            if m:
                alts.append((m.group(1), bool(m.group(2))))
        if alts:
            groups.append(alts)
    return groups


def base_packages(zip_path: Path) -> dict[str, str]:
    with zipfile.ZipFile(zip_path) as z:
        status = z.read("var/lib/dpkg/status").decode("utf-8", "replace")
    return {s["Package"]: s.get("Version", "") for s in parse_stanzas(status) if "Package" in s}


def resolve(wanted: list[str], index: dict, provides: dict, base: dict) -> list[str]:
    order, seen = [], set()

    def pick(name: str) -> str | None:
        if name in index:
            return name
        cands = provides.get(name) or []
        return cands[0] if cands else None

    def visit(name: str, constrained: bool, required_by: str) -> None:
        real = pick(name)
        if real is None:
            if name in base:
                return
            raise SystemExit(f"package not found in index: {name} (required by {required_by})")
        if real in seen:
            return
        if real in base and not (constrained and base[real] != index[real]["Version"]):
            return
        seen.add(real)
        st = index[real]
        for field in ("Pre-Depends", "Depends"):
            for alts in parse_deps(st.get(field, "")):
                # first alternative that exists (in index or base)
                chosen = next((a for a in alts if pick(a[0]) or a[0] in base), alts[0])
                visit(chosen[0], chosen[1], real)
        order.append(real)

    for name in wanted:
        visit(name, False, "packages.txt")
    return order


def read_ar(data: bytes) -> dict[str, bytes]:
    if data[:8] != b"!<arch>\n":
        raise ValueError("not an ar archive")
    members, off = {}, 8
    while off + 60 <= len(data):
        hdr = data[off:off + 60]
        name = hdr[:16].decode("ascii").strip().rstrip("/")
        size = int(hdr[48:58].decode("ascii").strip())
        off += 60
        members[name] = data[off:off + size]
        off += size + (size % 2)
    return members


def rel_link(link_rel: str, target_abs: str) -> str:
    target_rel = target_abs[len(TERMUX_PREFIX):].lstrip("/")
    return os.path.relpath(target_rel, os.path.dirname(link_rel) or ".")


def place_symlink(root: Path, link_rel: str, target: str, owned: set[str]) -> bool:
    if target.startswith(TERMUX_PREFIX + "/") or target == TERMUX_PREFIX:
        target = rel_link(link_rel, target)
    elif target.startswith("/"):
        log(f"  skip symlink outside prefix: {link_rel} -> {target}")
        return False
    if len(target.encode()) > 99:
        raise SystemExit(f"symlink target too long for tar header: {link_rel} -> {target}")
    path = root / link_rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.exists():
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    os.symlink(target, path)
    owned.add(link_rel)
    return True


def unpack_deb(deb: bytes, root: Path, owned: set[str]) -> tuple[dict, list[str], str]:
    members = read_ar(deb)
    ctrl_key = next(k for k in members if k.startswith("control.tar"))
    data_key = next(k for k in members if k.startswith("data.tar"))
    control, postinst = {}, ""
    with tarfile.open(fileobj=io.BytesIO(members[ctrl_key]), mode="r:*") as t:
        for m in t.getmembers():
            base = m.name.lstrip("./")
            if base == "control":
                control = parse_stanzas(t.extractfile(m).read().decode("utf-8", "replace"))[0]
            elif base == "postinst":
                postinst = t.extractfile(m).read().decode("utf-8", "replace")
    files: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(members[data_key]), mode="r:*") as t:
        for m in t.getmembers():
            name = m.name.lstrip("./")
            if not name.startswith(DATA_PREFIX):
                continue
            rel = name[len(DATA_PREFIX):]
            if not rel or rel.startswith(TRIM_PREFIXES) or ".." in rel.split("/"):
                continue
            path = root / rel
            if m.isdir():
                path.mkdir(parents=True, exist_ok=True)
            elif m.issym():
                if place_symlink(root, rel, m.linkname, owned):
                    files.append(rel)
            elif m.islnk():
                src = m.linkname.lstrip("./")
                src_rel = src[len(DATA_PREFIX):] if src.startswith(DATA_PREFIX) else src
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(root / src_rel, path)
                owned.add(rel)
                files.append(rel)
            elif m.isfile():
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.is_symlink():
                    path.unlink()
                with t.extractfile(m) as src, open(path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                os.chmod(path, m.mode & 0o7777 or 0o644)
                owned.add(rel)
                files.append(rel)
    return control, files, postinst


def apply_alternatives(postinst: str, root: Path, owned: set[str]) -> list[str]:
    """Recreate update-alternatives links declared in a Termux postinst."""
    text = postinst.replace("${PREFIX}", TERMUX_PREFIX).replace("$PREFIX", TERMUX_PREFIX)
    made = []
    pairs = re.findall(r"--install\s+(\S+)\s+\S+\s+(\S+)\s+\d+", text)
    pairs += re.findall(r"--slave\s+(\S+)\s+\S+\s+(\S+)", text)
    for link, target in pairs:
        link, target = link.strip("\"'"), target.strip("\"'")
        if not link.startswith(TERMUX_PREFIX + "/") or not target.startswith(TERMUX_PREFIX + "/"):
            continue
        link_rel = link[len(TERMUX_PREFIX) + 1:]
        if link_rel.startswith(TRIM_PREFIXES):
            continue
        target_rel = target[len(TERMUX_PREFIX) + 1:]
        if not (root / target_rel).exists():
            continue
        if place_symlink(root, link_rel, target, owned):
            made.append(link_rel)
    return made


def add_sdk_layout(root: Path, android_jar: Path, api: int, build_tools_ver: str, owned: set[str]) -> None:
    plat = f"{SDK_REL}/platforms/android-{api}"
    (root / plat).mkdir(parents=True, exist_ok=True)
    shutil.copy2(android_jar, root / plat / "android.jar")
    (root / plat / "source.properties").write_text(
        f"Pkg.Desc=Android SDK Platform {api}\nPkg.Revision=1\nAndroidVersion.ApiLevel={api}\n", encoding="utf-8")
    owned.update({f"{plat}/android.jar", f"{plat}/source.properties"})
    bt = f"{SDK_REL}/build-tools/{build_tools_ver}"
    for tool in ("aapt", "aapt2", "zipalign", "d8", "apksigner", "aidl"):
        if (root / "bin" / tool).exists():
            place_symlink(root, f"{bt}/{tool}", f"{TERMUX_PREFIX}/bin/{tool}", owned)
    for tool in ("adb", "fastboot"):
        if (root / "bin" / tool).exists():
            place_symlink(root, f"{SDK_REL}/platform-tools/{tool}", f"{TERMUX_PREFIX}/bin/{tool}", owned)


def add_rea(root: Path, rea_dir: Path, jadx_mcp_jar: Path | None, owned: set[str]) -> str:
    pkg_dir = rea_dir / "lib/node_modules/rea-agents"
    if not (pkg_dir / "package.json").is_file():
        raise SystemExit(f"rea-agents not found under {rea_dir} (npm install -g --prefix)")
    dest_rel = "lib/node_modules/rea-agents"
    shutil.copytree(pkg_dir, root / dest_rel, symlinks=True)
    for p in (root / dest_rel).rglob("*"):
        if p.is_symlink():
            tgt = os.readlink(p)
            if tgt.startswith("/"):
                p.unlink()  # host-absolute links (none expected) cannot ship
                continue
        rel = p.relative_to(root).as_posix()
        if p.is_file() or p.is_symlink():
            owned.add(rel)
    entry = root / dest_rel / "scripts/rea.mjs"
    src = entry.read_text(encoding="utf-8")
    if src.startswith("#!"):
        # /usr/bin/env does not exist on Android; the installer rewrites Termux
        # shebangs to the real prefix.
        entry.write_text(f"#!{TERMUX_PREFIX}/bin/env node\n" + src.split("\n", 1)[1], encoding="utf-8")
    os.chmod(entry, 0o755)
    for name in ("rea", "rea-agents"):
        place_symlink(root, f"bin/{name}", f"{TERMUX_PREFIX}/{dest_rel}/scripts/rea.mjs", owned)
    if jadx_mcp_jar:
        jar_rel = f"share/rea/{jadx_mcp_jar.name}"
        (root / jar_rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(jadx_mcp_jar, root / jar_rel)
        owned.add(jar_rel)
    import json
    return json.loads((pkg_dir / "package.json").read_text())["version"]


# Entry points that must exist (and resolve inside the prefix) in the layer.
REQUIRED = {
    "openjdk-21": ["bin/java", "bin/javac", "bin/keytool", "bin/jar"],
    "aapt": ["bin/aapt", "bin/zipalign"],
    "aapt2": ["bin/aapt2"],
    "d8": ["bin/d8"],
    "apksigner": ["bin/apksigner"],
    "android-tools": ["bin/adb", "bin/fastboot"],
    "kotlin": ["bin/kotlinc"],
    "nodejs-lts": ["bin/node", "bin/npm"],
    "jadx": ["bin/jadx"],
    "apktool": ["bin/apktool"],
}


def add_binary(root: Path, spec: str, owned: set[str]) -> tuple[str, str, str]:
    """NAME:VERSION:PATH -> install PATH as bin/<basename(PATH)>, return (name, version, rel)."""
    name, version, path = spec.split(":", 2)
    src = Path(path)
    if not src.is_file():
        raise SystemExit(f"--binary file not found: {src}")
    rel = f"bin/{src.name}"
    (root / "bin").mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, root / rel)
    os.chmod(root / rel, 0o755)
    owned.add(rel)
    return name, version, rel


def add_license(root: Path, spec: str, owned: set[str]) -> str:
    """NAME:PATH -> share/licenses/NAME/<basename(PATH)> (kept: not under the trimmed doc paths)."""
    name, path = spec.split(":", 1)
    rel = f"share/licenses/{name}/{Path(path).name}"
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, root / rel)
    owned.add(rel)
    return rel


def verify_layer(root: Path, packages: list[str], api: int, with_rea: bool, extra: list[str] = ()) -> None:
    need = [p for pkg in packages for p in REQUIRED.get(pkg, [])] + list(extra)
    need += [f"{SDK_REL}/platforms/android-{api}/android.jar"]
    if with_rea:
        need += ["bin/rea", "lib/node_modules/rea-agents/scripts/rea.mjs"]
    missing = []
    for rel in need:
        path = root / rel
        resolved = os.path.realpath(path)
        ok = path.exists() and (resolved == str(root.resolve()) or resolved.startswith(str(root.resolve()) + os.sep))
        target = f" -> {os.readlink(path)}" if path.is_symlink() else ""
        log(f"  verify {'OK  ' if ok else 'MISSING'} {rel}{target}")
        if not ok:
            missing.append(rel)
    if missing:
        raise SystemExit(f"toolchains layer is missing required entry points: {', '.join(missing)}")


def write_pkg_db(root: Path, name: str, version: str, arch: str, files: list[str]) -> list[str]:
    d = "var/lib/pkg/installed"
    (root / d).mkdir(parents=True, exist_ok=True)
    (root / d / f"{name}.meta").write_text(f"name={name}\nversion={version}\narch={arch}\n", encoding="utf-8")
    (root / d / f"{name}.files").write_text("\n".join(sorted(set(files))) + "\n", encoding="utf-8")
    return [f"{d}/{name}.meta", f"{d}/{name}.files"]


def make_tar(root: Path, out: Path) -> None:
    def norm(ti: tarfile.TarInfo) -> tarfile.TarInfo:
        ti.uid = ti.gid = 0
        ti.uname = ti.gname = ""
        ti.mtime = 0
        return ti
    tmp = out.with_suffix(".tmp")
    # GNU format: long names use 'L' records, which TarExtractor understands
    # (it skips PAX 'x' headers).
    with tarfile.open(tmp, "w:gz", format=tarfile.GNU_FORMAT, compresslevel=9) as tar:
        for p in sorted(root.rglob("*")):
            tar.add(p, arcname=p.relative_to(root).as_posix(), recursive=False, filter=norm)
    tmp.replace(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--packages", type=Path, default=ENV_DIR / "toolchains/packages.txt")
    ap.add_argument("--bootstrap-zip", type=Path, default=ENV_DIR / "bootstrap/bootstrap-aarch64.zip")
    ap.add_argument("--android-jar", type=Path, required=True)
    ap.add_argument("--android-api", type=int, required=True)
    ap.add_argument("--rea-dir", type=Path, help="npm -g --prefix dir containing lib/node_modules/rea-agents")
    ap.add_argument("--jadx-mcp-jar", type=Path, help="verified jadx-headless-mcp jar for REA")
    ap.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "agy-toolchain-debs")
    ap.add_argument("--mirror", action="append", help="override repo.conf mirrors (repeatable)")
    ap.add_argument("--binary", action="append", default=[], metavar="NAME:VERSION:PATH",
                    help="prebuilt aarch64-android executable installed as bin/<file name> (repeatable)")
    ap.add_argument("--license", action="append", default=[], metavar="NAME:PATH",
                    help="license/notice file shipped under share/licenses/NAME/ (repeatable)")
    args = ap.parse_args()

    wanted = read_list(args.packages)
    base = base_packages(args.bootstrap_zip)
    index_text, mirror = None, None
    for m in (args.mirror or repo_mirrors()):
        try:
            index_text = fetch(f"{m}/dists/stable/main/binary-aarch64/Packages").decode("utf-8", "replace")
            mirror = m
            break
        except Exception as e:  # try the next mirror
            log(f"mirror failed: {m}: {e}")
    if index_text is None:
        raise SystemExit("no Termux mirror reachable")
    index, provides = {}, {}
    for st in parse_stanzas(index_text):
        if "Package" not in st:
            continue
        index[st["Package"]] = st
        for alts in parse_deps(st.get("Provides", "")):
            for name, _ in alts:
                provides.setdefault(name, []).append(st["Package"])
    order = resolve(wanted, index, provides, base)
    log(f"mirror {mirror}; {len(order)} packages (base has {len(base)}): {' '.join(order)}")

    args.cache.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="agy-toolchains-"))
    owned: set[str] = set()
    contents, total = [], 0
    try:
        for name in order:
            st = index[name]
            fn = st["Filename"]
            cached = args.cache / os.path.basename(fn)
            if not cached.is_file() or hashlib.sha256(cached.read_bytes()).hexdigest() != st["SHA256"]:
                cached.write_bytes(fetch(f"{mirror}/{fn}"))
            data = cached.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest != st["SHA256"]:
                raise SystemExit(f"SHA-256 mismatch for {fn}: {digest} != {st['SHA256']}")
            total += len(data)
            control, files, postinst = unpack_deb(data, root, owned)
            files += apply_alternatives(postinst, root, owned)
            owned.update(write_pkg_db(root, name, control.get("Version", st["Version"]),
                                      control.get("Architecture", "aarch64"), files))
            contents.append(f"{name} {st['Version']}")
            log(f"  {name} {st['Version']} ({len(data) // 1024} KiB, {len(files)} files)")

        bt_ver = index.get("d8", {}).get("Version", "37.0.0").split("-")[0]
        add_sdk_layout(root, args.android_jar, args.android_api, bt_ver, owned)
        contents.append(f"android-sdk platforms/android-{args.android_api} build-tools/{bt_ver}")
        if args.rea_dir:
            ver = add_rea(root, args.rea_dir, args.jadx_mcp_jar, owned)
            contents.append(f"rea-agents {ver} (npm)")
            if args.jadx_mcp_jar:
                contents.append(f"{args.jadx_mcp_jar.name}")
            owned.update(write_pkg_db(root, "rea-agents", ver, "all",
                                      [p for p in owned if p.startswith("lib/node_modules/rea-agents/")
                                       or p in ("bin/rea", "bin/rea-agents") or p.startswith("share/rea/")]))

        bin_rels = []
        for spec in args.binary:
            name, ver, rel = add_binary(root, spec, owned)
            lic = [add_license(root, l, owned) for l in args.license if l.split(":", 1)[0] == name]
            owned.update(write_pkg_db(root, name, ver, "aarch64", [rel] + lic))
            contents.append(f"{name} {ver} (prebuilt)")
            bin_rels.append(rel)
        for l in args.license:
            if l.split(":", 1)[0] not in {b.split(":", 1)[0] for b in args.binary}:
                add_license(root, l, owned)
        verify_layer(root, wanted, args.android_api, bool(args.rea_dir), bin_rels)

        state = "var/lib/agy"
        (root / state).mkdir(parents=True, exist_ok=True)
        (root / state / "toolchains.contents").write_text("\n".join(contents) + "\n", encoding="utf-8")
        owned.add(f"{state}/toolchains.contents")
        # Installed-file list, used to remove files dropped by a later version.
        (root / state / "toolchains.files").write_text("\n".join(sorted(owned)) + "\n", encoding="utf-8")

        args.out.mkdir(parents=True, exist_ok=True)
        tar_path = args.out / "toolchains.tar.gz"
        make_tar(root, tar_path)
        sha = hashlib.sha256(tar_path.read_bytes()).hexdigest()
        (args.out / "toolchains.sha256").write_text(sha + "\n", encoding="utf-8")
        (args.out / "toolchains-contents.txt").write_text("\n".join(contents) + "\n", encoding="utf-8")
        size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink())
        log(f"debs downloaded: {total / 2**20:.1f} MiB; installed size: {size / 2**20:.1f} MiB; "
            f"toolchains.tar.gz: {tar_path.stat().st_size / 2**20:.1f} MiB sha256={sha}")
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
