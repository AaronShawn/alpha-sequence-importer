"""用 ffmpeg CLI 生成 Blender 无法编码的格式(VP9 alpha / ProRes4444 alpha / APNG / GIF),
并对每个视频资产导出 ffprobe JSON 供测试交叉验证。

python tests/ffmpeg_gen.py --assets tests/assets --ffprobe auto
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")


def find_ffmpeg():
    p = shutil.which("ffmpeg")
    return p


def run(cmd):
    print(">>", " ".join(cmd))
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0:
        print(res.stderr.decode("utf-8", "ignore")[-1200:])
        raise SystemExit("ffmpeg failed: " + " ".join(cmd))


def probe(path, ffprobe):
    res = subprocess.run([ffprobe, "-v", "quiet", "-print_format", "json",
                          "-show_format", "-show_streams", path], capture_output=True)
    try:
        data = json.loads(res.stdout.decode("utf-8", "ignore"))
    except Exception:
        data = {"error": "probe failed"}
    out = os.path.splitext(path)[0] + ".ffprobe.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", default=ASSETS)
    args = ap.parse_args()
    A = args.assets

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("SKIP: ffmpeg not found")
        return
    ffprobe = shutil.which("ffprobe")

    seqdir = os.path.join(A, "seqA")
    frames = sorted(glob.glob(os.path.join(seqdir, "ani_*.png")))
    assert frames, "run assets_gen.py first"
    first_num = int(os.path.splitext(os.path.basename(frames[0]))[0].split("_")[1])
    SN = ["-start_number", str(first_num)]

    # VP9 with alpha (yuva420p); -auto-alt-ref 0 为 alpha 必需
    run([ffmpeg, "-y", "-framerate", "24"] + SN + ["-i", os.path.join(seqdir, "ani_%04d.png")] + ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0",
                "-r", "24", os.path.join(A, "vp9_alpha.webm")])

    # ProRes 4444 with alpha
    run([ffmpeg, "-y", "-framerate", "24"] + SN + ["-i", os.path.join(seqdir, "ani_%04d.png")] + ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
                "-r", "24", os.path.join(A, "prores4444_alpha.mov")])

    # QuickTime Animation (QTRLE) with alpha
    run([ffmpeg, "-y", "-framerate", "24"] + SN + ["-i", os.path.join(seqdir, "ani_%04d.png")] + ["-c:v", "qtrle", "-pix_fmt", "argb", "-r", "24",
                os.path.join(A, "qtrle_alpha_ff.mov")])

    # APNG
    run([ffmpeg, "-y", "-framerate", "12"] + SN +
        ["-i", os.path.join(seqdir, "ani_%04d.png"),
         "-plays", "0", os.path.join(A, "anim.apng")])

    # GIF (透明: 用 alpha 转 1-bit)
    run([ffmpeg, "-y", "-framerate", "12"] + SN +
        ["-i", os.path.join(seqdir, "ani_%04d.png"),
         os.path.join(A, "anim.gif")])

    # H.264 (无 alpha)
    run([ffmpeg, "-y", "-framerate", "24"] + SN + ["-i", os.path.join(seqdir, "ani_%04d.png")] + ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "24",
                os.path.join(A, "h264_ff.mp4")])

    if ffprobe:
        for f in ("vp9_alpha.webm", "prores4444_alpha.mov", "qtrle_alpha_ff.mov",
                  "anim.apng", "anim.gif", "h264_ff.mp4",
                  "qtrle_alpha.mov", "prores4444.mov", "h264.mp4", "vp9_opaque.webm"):
            p = os.path.join(A, f)
            if os.path.exists(p):
                info = probe(p, ffprobe)
                streams = info.get("streams", [])
                if streams:
                    s = streams[0]
                    print("PROBE %s: codec=%s pixfmt=%s rate=%s size=%sx%s" % (
                        f, s.get("codec_name"), s.get("pix_fmt"),
                        s.get("avg_frame_rate"), s.get("width"), s.get("height")))
    print("FFMPEG ASSETS DONE")


if __name__ == "__main__":
    main()
