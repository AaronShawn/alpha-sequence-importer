"""格式常量与按扩展名的默认行为表。"""

# Blender 可读且可能带 alpha 的图片扩展名（可成序列）
IMAGE_EXTS = {
    ".png", ".tga", ".tif", ".tiff", ".exr", ".dpx", ".cin",
    ".jp2", ".j2k", ".webp", ".hdr", ".bmp", ".iris", ".targa",
}

# 无 alpha 的常见图片扩展名（允许导入，但提示可能不透明）
IMAGE_NO_ALPHA_EXTS = {".jpg", ".jpeg", ".gif"}  # gif 在视频分支处理

# Blender(FFmpeg) 可读的视频/动画容器扩展名
VIDEO_EXTS = {
    ".webm", ".mkv", ".mp4", ".m4v", ".mov", ".avi", ".gif",
    ".mpg", ".mpeg", ".m2ts", ".mts", ".wmv", ".flv", ".ogv",
    ".3gp", ".ts", ".vob", ".asf", ".f4v",
}

# 文件浏览器过滤串
FILTER_GLOB = ("*.png;*.jpg;*.jpeg;*.tga;*.tif;*.tiff;*.exr;*.dpx;*.cin;*.jp2;*.j2k;"
               "*.webp;*.hdr;*.bmp;*.iris;*.webm;*.mkv;*.mp4;*.m4v;*.mov;*.avi;*.gif;"
               "*.mpg;*.mpeg;*.m2ts;*.mts;*.wmv;*.flv;*.ogv;*.3gp;*.ts;*.vob;*.asf;*.f4v")

# 每种扩展名的 alpha 期望: "yes" / "no" / "maybe" / "binary"
ALPHA_EXPECT = {
    ".png": "yes", ".tga": "yes", ".tif": "maybe", ".tiff": "maybe",
    ".exr": "yes", ".dpx": "maybe", ".cin": "maybe", ".jp2": "maybe",
    ".j2k": "maybe", ".webp": "yes", ".hdr": "no", ".bmp": "maybe",
    ".jpg": "no", ".jpeg": "no",
    # 视频容器: 编码器决定 alpha（ProRes4444/QTRLE/PNG 有，H.264/HEVC 无）
    ".webm": "maybe", ".mkv": "maybe", ".mov": "maybe", ".avi": "maybe",
    ".gif": "binary",
    ".mp4": "no", ".m4v": "no", ".3gp": "no", ".f4v": "no",
    ".mpg": "no", ".mpeg": "no", ".m2ts": "no", ".mts": "no",
    ".wmv": "no", ".flv": "no", ".ogv": "maybe", ".ts": "no", ".vob": "no",
    ".asf": "no",
}

# 直通(premultiplied) alpha 的扩展名（EXR/DPX/CIN 数据本身就是预乘）
PREMUL_EXTS = {".exr", ".dpx", ".cin"}

# 线性颜色空间扩展名
LINEAR_EXTS = {".exr", ".dpx", ".cin", ".hdr"}

# 视频编码 fourcc -> alpha 可能性（mp4/mov 嗅探用）
CODEC_ALPHA = {
    "ap4h": "yes", "ap4x": "yes",          # ProRes 4444 / 4444 XQ
    "apcn": "no", "apch": "no", "apcs": "no", "apco": "no",  # ProRes 422 系列
    "rle ": "yes", "qtrle": "yes", "png ": "yes", "v210 ": "no",
    "avc1": "no", "avc3": "no", "hvc1": "no", "hev1": "no",
    "mp4v": "no", "vp09": "maybe", "av01": "maybe", "vp08": "maybe",
    "mjpa": "no", "jpeg": "no",
}

# 常见视频编码的友好名字（提示用）
CODEC_LABEL = {
    "avc1": "H.264/AVC", "avc3": "H.264/AVC", "hvc1": "H.265/HEVC",
    "hev1": "H.265/HEVC", "mp4v": "MPEG-4 Part 2", "ap4h": "ProRes 4444",
    "ap4x": "ProRes 4444 XQ", "apcn": "ProRes 422", "qtrle": "QuickTime Animation (RLE)",
    "png ": "PNG-in-MOV", "vp09": "VP9", "vp08": "VP8", "av01": "AV1",
    # ffprobe 的 codec_name(容器嗅探缺 fourcc 时使用)
    "h264": "H.264/AVC", "hevc": "H.265/HEVC", "prores": "ProRes",
    "vp9": "VP9", "vp8": "VP8", "av1": "AV1", "gif": "GIF", "apng": "APNG",
}

# FFmpeg pix_fmt 含 alpha 的判定：像素格式名含这些关键字即认为带 alpha
PIXFMT_ALPHA_KEYWORDS = ("yuva", "argb", "bgra", "rgba", "abgr", "ayuv", "ya8", "ya16")
