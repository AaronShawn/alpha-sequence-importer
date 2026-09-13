"""视频智能探测: 帧率/尺寸/帧数/编码器/alpha 可能性。

三级策略:
1. 纯 Python 容器嗅探 (MP4/MOV box、MKV/WebM EBML、GIF、APNG) —— 无外部依赖;
2. ffprobe (若系统可用, 由用户在偏好中指定或 PATH 自动查找);
3. Blender 原生 MovieClip (Blender 能解码时提供权威的帧数与尺寸)。
"""

import os
import struct
import shutil
import subprocess
import json

from . import consts


def probe_video(path, ffprobe_path=None, use_movieclip=True):
    """返回 dict: fps, width, height, frames, codec, codec_label, has_alpha, src, notes"""
    info = {"fps": None, "width": None, "height": None, "frames": None,
            "codec": None, "codec_label": None, "has_alpha": None, "src": None}
    notes = []
    ext = os.path.splitext(path)[1].lower()

    sniffed = _sniff_container(path, ext)
    if sniffed:
        for k, v in sniffed.items():
            if v is not None and info.get(k) is None:
                info[k] = v
        if sniffed.get("src"):
            info["src"] = sniffed["src"]

    ff = _probe_ffprobe(path, ffprobe_path)
    if ff:
        # ffprobe 的 avg/r 帧率最准确
        for k in ("fps", "width", "height", "frames"):
            if ff.get(k) is not None:
                info[k] = ff[k]
        info["codec"] = ff.get("codec_name") or info["codec"]
        if ff.get("pix_fmt_alpha") is not None:
            info["has_alpha"] = "yes" if ff["pix_fmt_alpha"] else "no"
        info["src"] = (info.get("src") or "") + "+ffprobe"

    if use_movieclip and (info["frames"] is None or info["width"] is None):
        mc = _probe_movieclip(path)
        if mc:
            for k in ("width", "height", "frames"):
                if info.get(k) is None and mc.get(k) is not None:
                    info[k] = mc[k]
            info["src"] = (info.get("src") or "") + "+movieclip"
        else:
            notes.append(('WARNING', "Blender 的 FFmpeg 无法解码此视频（%s 容器或编码不支持）" % ext))

    # alpha 兜底: 容器嗅探编码 fourcc -> 扩展名经验表
    if info["has_alpha"] is None:
        codec = (info.get("codec") or "").lower()
        if codec in consts.CODEC_ALPHA:
            info["has_alpha"] = consts.CODEC_ALPHA[codec]
        elif ext in consts.ALPHA_EXPECT:
            info["has_alpha"] = consts.ALPHA_EXPECT[ext]
        else:
            info["has_alpha"] = "maybe"

    info["codec_label"] = _friendly_codec(info.get("codec"), ff.get("codec_name") if ff else None)
    info["notes"] = notes
    return info


def _friendly_codec(codec, ffprobe_name):
    c = (codec or "").lower()
    if c in consts.CODEC_LABEL:
        return consts.CODEC_LABEL[c]
    if ffprobe_name:
        return ffprobe_name.upper()
    return c or None


# ---------------------------------------------------------------- container sniff

def _sniff_container(path, ext):
    try:
        if ext in (".mp4", ".mov", ".m4v", ".3gp", ".f4v"):
            return _sniff_mp4(path)
        if ext in (".mkv", ".webm"):
            return _sniff_mkv(path)
        if ext == ".gif":
            return _sniff_gif(path)
        if ext == ".png":
            return _sniff_apng(path)
    except Exception:
        return None
    return None


def _iter_boxes(f, start, end, depth=0):
    """MP4/MOV box 迭代器: (type, payload_offset, payload_end)"""
    pos = start
    while pos + 8 <= end and depth < 8:
        f.seek(pos)
        header = f.read(8)
        if len(header) < 8:
            return
        size = struct.unpack(">I", header[:4])[0]
        btype = header[4:8]
        head = 8
        if size == 1:
            ext = f.read(8)
            size = struct.unpack(">Q", ext)[0]
            head = 16
        elif size == 0:
            size = end - pos
        if size < head or pos + size > end:
            return
        yield btype, pos + head, pos + size
        pos += size


def _find_box(f, start, end, wanted):
    for btype, off, bend in _iter_boxes(f, start, end):
        if btype == wanted:
            return off, bend
    return None


def _sniff_mp4(path):
    """解析 moov: mdhd(timescale/duration) + stts(ticks) + stsz(样本数) + stsd(编码/尺寸)。"""
    out = {"src": "container(mp4/mov)"}
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        moov = _find_box(f, 0, size, b"moov")
        if not moov:
            return None
        moff, mend = moov
        for btype, off, bend in _iter_boxes(f, moff, mend):
            if btype != b"trak":
                continue
            mdia = _find_box(f, off, bend, b"mdia")
            if not mdia:
                continue
            # mdhd -> timescale
            timescale = None
            mdhd = _find_box(f, mdia[0], mdia[1], b"mdhd")
            if mdhd:
                f.seek(mdhd[0])
                data = f.read(mdhd[1] - mdhd[0])
                version = data[0]
                if version == 1 and len(data) >= 28:
                    timescale = struct.unpack(">I", data[20:24])[0]
                elif version == 0 and len(data) >= 20:
                    timescale = struct.unpack(">I", data[12:16])[0]
            if not timescale:
                continue
            # stbl 嵌套在 mdia > minf 之下
            minf = _find_box(f, mdia[0], mdia[1], b"minf")
            stbl = _find_box(f, minf[0], minf[1], b"stbl") if minf else None
            if not stbl:
                continue
            total_ticks = 0
            stts = _find_box(f, stbl[0], stbl[1], b"stts")
            if stts:
                f.seek(stts[0])
                data = f.read(min(stts[1] - stts[0], 65536))
                n = struct.unpack(">I", data[4:8])[0] if len(data) >= 8 else 0
                for i in range(n):
                    p = 8 + i * 8
                    if p + 8 > len(data):
                        break
                    cnt, delta = struct.unpack(">II", data[p:p + 8])
                    total_ticks += cnt * delta
            samples = None
            stsz = _find_box(f, stbl[0], stbl[1], b"stsz")
            if stsz:
                f.seek(stsz[0] + 4)
                data = f.read(8)
                if len(data) == 8:
                    samples = struct.unpack(">I", data[4:8])[0]
            # stsd -> codec fourcc + width/height
            # stsd 载荷: [版本标志4][entry_count4][entry: size4 + fourcc4 + SampleEntry...]
            # VisualSampleEntry: body=entry+8(预定义/保留字段10字节后) -> width 在载荷+34
            stsd = _find_box(f, stbl[0], stbl[1], b"stsd")
            if stsd:
                f.seek(stsd[0])
                data = f.read(44)
                if len(data) >= 16:
                    fourcc = data[12:16].decode("latin1").strip()
                    out["codec"] = fourcc
                    if len(data) >= 38:
                        w, h = struct.unpack(">HH", data[34:38])
                        if w and h:
                            out["width"], out["height"] = w, h
            if samples and total_ticks:
                out["fps"] = samples / (total_ticks / timescale)
                out["frames"] = samples
                return out
    return out if out.get("codec") else None


def _read_vint(f, max_bytes=8, keep_marker=False):
    """读 EBML varint, 返回 (value, length)。

    ID 的标记位属于值本身(keep_marker=True); 尺寸的标记位需剥离。
    """
    first = f.read(1)
    if not first:
        return None, 0
    b0 = first[0]
    if b0 == 0:
        return None, 0
    length = 1
    mask = 0x80
    while not (b0 & mask):
        mask >>= 1
        length += 1
        if length > max_bytes:
            return None, 0
    rest = f.read(length - 1)
    if keep_marker:
        val = b0
        for byte in rest:
            val = (val << 8) | byte
    else:
        val = b0 & (mask - 1) if mask > 1 else 0
        for byte in rest:
            val = (val << 8) | byte
    return val, length


def _sniff_mkv(path):
    """EBML: Segment -> Info(TimecodeScale/Duration), Tracks(TrackEntry(DefaultDuration/
    Video(PixelWidth/PixelHeight), CodecID, MaxBlockAdditionID))"""
    out = {"src": "container(mkv/webm)"}
    scale = 1_000_000
    with open(path, "rb") as f:
        # 跳过 EBML 头, 定位 Segment
        seg_off = None
        f.seek(0)
        data_head = f.read(4096)
        idx = data_head.find(b"\x18\x53\x80\x67")
        if idx >= 0:
            f.seek(idx + 4)
            _, n = _read_vint(f)
            seg_off = f.tell()
        if seg_off is None:
            return None
        f.seek(seg_off)
        seg_end = os.path.getsize(path)

        def walk(start, end, depth):
            pos = start
            while pos < end and depth < 6:
                f.seek(pos)
                eid, n1 = _read_vint(f, keep_marker=True)
                if eid is None:
                    return
                size, n2 = _read_vint(f)
                if size is None:
                    return
                dstart = f.tell()
                if eid == 0x1549A966:      # Info
                    walk(dstart, min(dstart + size, end), depth + 1)
                elif eid == 0x1654AE6B:    # Tracks
                    walk(dstart, min(dstart + size, end), depth + 1)
                elif eid == 0xAE:          # TrackEntry
                    walk(dstart, min(dstart + size, end), depth + 1)
                elif eid == 0xE0:          # Video
                    walk(dstart, min(dstart + size, end), depth + 1)
                elif eid == 0x2AD7B1:      # TimecodeScale
                    raw = f.read(size)
                    if raw:
                        v = int.from_bytes(raw, "big")
                        if v:
                            nonlocal scale
                            scale = v
                elif eid == 0x23E383:      # DefaultDuration (ns/帧)
                    raw = f.read(size)
                    if raw:
                        dd = int.from_bytes(raw, "big")
                        if dd:
                            out.setdefault("fps", 1e9 / dd)
                elif eid == 0x4489:        # Duration (float)
                    raw = f.read(size)
                    if len(raw) in (4, 8):
                        dur = struct.unpack(">d" if len(raw) == 8 else ">f", raw)[0]
                        out.setdefault("_duration_ns", dur * scale)
                elif eid == 0xB0:          # PixelWidth
                    raw = f.read(size)
                    if raw:
                        out.setdefault("width", int.from_bytes(raw, "big"))
                elif eid == 0xBA:          # PixelHeight
                    raw = f.read(size)
                    if raw:
                        out.setdefault("height", int.from_bytes(raw, "big"))
                elif eid == 0x86:          # CodecID
                    raw = f.read(size)
                    cid = raw.decode("latin1", "ignore")
                    if cid.startswith("V_"):
                        out.setdefault("codec", {"V_VP9": "vp09", "V_VP8": "vp08",
                                                 "V_AV1": "av01"}.get(cid, cid))
                elif eid == 0x55EE:        # MaxBlockAdditionID (>=1 提示可能用 BlockAdditional 携带 VP9 alpha)
                    raw = f.read(size)
                    if raw and int.from_bytes(raw, "big") >= 1:
                        out.setdefault("_block_add", True)
                pos = dstart + size

        walk(seg_off, seg_end, 0)

    if out.get("_duration_ns") and out.get("fps"):
        out["frames"] = int(out["_duration_ns"] / (1e9 / out["fps"]) + 0.5)
    if out.get("codec") == "vp09" and out.get("_block_add"):
        out["has_alpha"] = "maybe"
    return out


def _sniff_gif(path):
    out = {"src": "container(gif)"}
    with open(path, "rb") as f:
        head = f.read(13)
        if len(head) < 13 or head[:3] not in (b"GIF", ):
            return None
        w, h = struct.unpack("<HH", head[6:10])
        out["width"], out["height"] = w, h
        delay_sum, n_frames = 0, 0
        first_delay = None
        # 扫描块找 GCE(0x21F904), 统计帧数; 上限 8MB 防御超大文件
        blob = f.read(8 * 1024 * 1024)
        i = 0
        while i < len(blob) - 4:
            if blob[i] == 0x21 and blob[i + 1] == 0xF9 and blob[i + 2] == 0x04:
                # GCE: 21 F9 04 [packed] [delay L] [delay H] [transp] [terminator]
                d = struct.unpack("<H", blob[i + 4:i + 6])[0]
                if d > 0:
                    if first_delay is None:
                        first_delay = d
                    delay_sum += d
                n_frames += 1
                i += 8
            else:
                i += 1
        if n_frames:
            out["frames"] = n_frames
            if first_delay:
                out["fps"] = 100.0 / first_delay
    return out


def _sniff_apng(path):
    out = {"src": "container(apng)"}
    from .utils import is_png_apng
    is_apng, frames = is_png_apng(path)
    if not is_apng:
        return None
    out["frames"] = frames
    # 宽高 + 首个 fcTL 延时
    with open(path, "rb") as f:
        sig = f.read(8)
        if sig != b"\x89PNG\r\n\x1a\n":
            return None
        while True:
            header = f.read(8)
            if len(header) < 8:
                break
            length = int.from_bytes(header[:4], "big")
            ctype = header[4:8]
            if ctype == b"IHDR":
                data = f.read(13)
                w, h = struct.unpack(">II", data[:8])
                out["width"], out["height"] = w, h
                f.seek(length - 13 + 4, 1)
            elif ctype == b"fcTL":
                data = f.read(26)
                dn, dd = struct.unpack(">HH", data[20:24])
                if dn:
                    out["fps"] = (dd or 100) / dn
                break
            else:
                f.seek(length + 4, 1)
    return out


# ---------------------------------------------------------------- ffprobe / movieclip

def _probe_ffprobe(path, ffprobe_path=None):
    if ffprobe_path is None:
        ffprobe_path = shutil.which("ffprobe")
    if not ffprobe_path or not os.path.exists(ffprobe_path):
        return None
    try:
        cmd = [ffprobe_path, "-v", "quiet", "-print_format", "json",
               "-show_format", "-show_streams", path]
        res = subprocess.run(cmd, capture_output=True, timeout=15)
        data = json.loads(res.stdout.decode("utf-8", "ignore"))
    except Exception:
        return None
    vstream = None
    for s in data.get("streams", []):
        if s.get("codec_type") == "video":
            vstream = s
            break
    if not vstream:
        return None
    out = {"src": "ffprobe"}
    def _rate(s):
        try:
            num, den = s.split("/")
            num, den = float(num), float(den)
            if den and num:
                return num / den
        except Exception:
            return None
        return None
    out["fps"] = _rate(vstream.get("avg_frame_rate", "0/0")) or _rate(vstream.get("r_frame_rate", "0/0"))
    out["width"] = vstream.get("width")
    out["height"] = vstream.get("height")
    out["frames"] = int(vstream["nb_frames"]) if str(vstream.get("nb_frames", "")).isdigit() else None
    out["codec_name"] = vstream.get("codec_name")
    pix = (vstream.get("pix_fmt") or "").lower()
    if pix:
        out["pix_fmt_alpha"] = any(k in pix for k in consts.PIXFMT_ALPHA_KEYWORDS)
        # VP9/VP8/AV1 的 alpha 存于 WebM 附加块(BlockAdditional), pix_fmt 不含 'a'
        # 不代表没有 alpha —— 这类编码交给容器嗅探判定, ffprobe 不下结论。
        if not out["pix_fmt_alpha"] and out["codec_name"] in ("vp9", "vp8", "av1"):
            out.pop("pix_fmt_alpha")
    return out


def _probe_movieclip(path):
    import bpy
    clip = None
    try:
        clip = bpy.data.movieclips.load(path, check_existing=True)
        if clip.size and clip.size[0] > 0:
            fps = getattr(clip, "fps", None)
            return {"width": clip.size[0], "height": clip.size[1],
                    "frames": clip.frame_duration, "fps": fps}
    except Exception:
        return None
    finally:
        # 只清理本次新建且无其他用户的 clip
        try:
            if clip is not None and clip.users == 0:
                bpy.data.movieclips.remove(clip)
        except Exception:
            pass
    return None
