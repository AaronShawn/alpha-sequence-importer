"""构建发布 zip。

Blender 4.2+ 扩展与 3.6~4.1 legacy 插件的 zip 布局互斥(4.5 的 addon_install
会拒绝根布局, 扩展校验要求根布局), 因此产出两个包:

- alpha_sequence_importer-<ver>.zip          扩展布局(4.2+, 平铺 + manifest)
- alpha_sequence_importer-<ver>-legacy.zip   legacy 布局(3.6~4.1, 包目录 + bl_info)

用法: python tools/build.py [--out dist]
"""

import argparse
import os
import re
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = "alpha_sequence_importer"


def read_version():
    init = open(os.path.join(ROOT, PKG, "__init__.py"), encoding="utf-8").read()
    m = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', init)
    if not m:
        raise SystemExit("cannot find bl_info version in %s/__init__.py" % PKG)
    version = ".".join(m.groups())
    # 扩展清单里的版本必须与 bl_info 一致, 否则 Blender 4.2+ 安装后版本显示/升级判断会错位
    manifest = open(os.path.join(ROOT, "blender_manifest.toml"), encoding="utf-8").read()
    mm = re.search(r'^version\s*=\s*"([^"]+)"', manifest, re.M)
    if not mm:
        raise SystemExit("cannot find version in blender_manifest.toml")
    if mm.group(1) != version:
        raise SystemExit(
            "version mismatch: bl_info=%s vs blender_manifest.toml=%s" % (version, mm.group(1))
        )
    return version


def iter_pkg():
    pkg = os.path.join(ROOT, PKG)
    for base, dirs, files in os.walk(pkg):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f.endswith(".py"):
                full = os.path.join(base, f)
                yield full, os.path.relpath(full, pkg).replace(os.sep, "/")


def build(out_dir, version):
    os.makedirs(out_dir, exist_ok=True)
    outputs = []

    # 扩展布局: 根 = manifest + 模块文件
    ext_dest = os.path.join(out_dir, "%s-%s.zip" % (PKG, version))
    with zipfile.ZipFile(ext_dest, "w", zipfile.ZIP_DEFLATED) as z:
        for fn in ("blender_manifest.toml", "LICENSE", "README.md"):
            p = os.path.join(ROOT, fn)
            if os.path.exists(p):
                z.write(p, fn)
        for full, rel in iter_pkg():
            z.write(full, rel)
    outputs.append(ext_dest)

    # legacy 布局: 根 = 包目录
    legacy_dest = os.path.join(out_dir, "%s-%s-legacy.zip" % (PKG, version))
    with zipfile.ZipFile(legacy_dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(ROOT, "LICENSE"), "LICENSE")
        z.write(os.path.join(ROOT, "README.md"), "README.md")
        for full, rel in iter_pkg():
            z.write(full, "%s/%s" % (PKG, rel))
    outputs.append(legacy_dest)

    for d in outputs:
        print("built:", d)
    return outputs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    args = ap.parse_args()
    build(args.out, read_version())
