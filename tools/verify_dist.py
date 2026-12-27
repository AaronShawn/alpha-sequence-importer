"""校验 dist/ 下的两个发布 zip 结构是否正确。

用法: python tools/verify_dist.py [dist_dir]

- 扩展包(Blender 4.2+): 根目录 = blender_manifest.toml + 模块文件(无外层包目录)
- legacy 包(Blender 3.6~4.1): 根目录 = alpha_sequence_importer/ 包目录 + bl_info
- 两个包都不得包含 __pycache__ / tests / tools / docs / zip
- 版本号必须与 blender_manifest.toml、bl_info 一致
"""

import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = "alpha_sequence_importer"


def read_manifest_version():
    s = open(os.path.join(ROOT, "blender_manifest.toml"), encoding="utf-8").read()
    m = re.search(r'^version\s*=\s*"([^"]+)"', s, re.M)
    if not m:
        raise SystemExit("blender_manifest.toml: missing version")
    return m.group(1)


def read_bl_info_version():
    s = open(os.path.join(ROOT, PKG, "__init__.py"), encoding="utf-8").read()
    m = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', s)
    if not m:
        raise SystemExit("%s/__init__.py: missing bl_info version" % PKG)
    return ".".join(m.groups())


def check(cond, msg):
    if not cond:
        raise SystemExit("FAIL: " + msg)


def verify(dist, version):
    ext = os.path.join(dist, "%s-%s.zip" % (PKG, version))
    legacy = os.path.join(dist, "%s-%s-legacy.zip" % (PKG, version))
    for p in (ext, legacy):
        check(os.path.exists(p), "missing %s" % p)

    forbidden = ("__pycache__/", "tests/", "tools/", "docs/")
    with zipfile.ZipFile(ext) as z:
        names = z.namelist()
        check("blender_manifest.toml" in names, "ext zip: manifest not at archive root")
        check("__init__.py" in names, "ext zip: package files not flattened at archive root")
        check(PKG + "/__init__.py" not in names, "ext zip: must not wrap files in a package dir")
        check(all(not n.endswith("/") for n in names), "ext zip: contains directory entries")
        for n in names:
            check(not n.startswith(forbidden), "ext zip: forbidden entry %s" % n)
            check(not n.endswith((".zip", ".pyc")), "ext zip: forbidden file %s" % n)
        manifest = z.read("blender_manifest.toml").decode("utf-8")
        m = re.search(r'^version\s*=\s*"([^"]+)"', manifest, re.M)
        check(m and m.group(1) == version, "ext zip: manifest version mismatch")
        check("id = \"%s\"" % PKG in manifest, "ext zip: manifest id mismatch")

    with zipfile.ZipFile(legacy) as z:
        names = z.namelist()
        check(PKG + "/__init__.py" in names, "legacy zip: package dir missing")
        check("blender_manifest.toml" not in names, "legacy zip: must not contain blender_manifest.toml")
        for n in names:
            check(not n.startswith(forbidden), "legacy zip: forbidden entry %s" % n)
            check(not n.endswith((".zip", ".pyc")), "legacy zip: forbidden file %s" % n)
        init = z.read(PKG + "/__init__.py").decode("utf-8")
        check("bl_info" in init, "legacy zip: missing bl_info")
        m = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', init)
        check(m and ".".join(m.groups()) == version, "legacy zip: bl_info version mismatch")

    for p in (ext, legacy):
        print("OK %s (%d bytes)" % (os.path.basename(p), os.path.getsize(p)))


def main():
    dist = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist")
    dist = os.path.abspath(dist)
    manifest_v = read_manifest_version()
    bl_info_v = read_bl_info_version()
    check(manifest_v == bl_info_v,
          "source version mismatch: manifest=%s bl_info=%s" % (manifest_v, bl_info_v))
    verify(dist, manifest_v)


if __name__ == "__main__":
    main()
