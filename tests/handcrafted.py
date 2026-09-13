"""手工构造最小 GIF / MKV 字节流, 用于容器嗅探单元测试。"""

import struct


def make_gif(frames=3, delay_cs=4, w=4, h=4):
    """最小 GIF89a: 每帧一个 GCE, delay 单位 1/100 秒。"""
    out = bytearray()
    out += b"GIF89a"
    out += struct.pack("<HH", w, h)
    out += bytes([0xF0, 0, 0])  # 全局色表标志+2bit色数, 背景色0, 长宽比0
    # 无全局色表简化: 局部色表 2 色
    for _ in range(frames):
        # GCE: 21 F9 04 [packed] [delay L] [delay H] [transp] [terminator]
        out += bytes([0x21, 0xF9, 0x04, 0x00]) + struct.pack("<H", delay_cs) + bytes([0x00, 0x00])
        out += bytes([0x2C]) + struct.pack("<HHHH", 0, 0, w, h)
        out += bytes([0x80, 2, 0, 0, 0, 0, 0, 0])  # 局部色表2色 + LZW min code
        out += bytes([0x02, 0x44, 0x01, 0x00])     # 极简图像数据
    out += bytes([0x3B])
    return bytes(out)


def _ebml_id(value):
    length = 0
    v = value
    while v:
        length += 1
        v >>= 8
    return value.to_bytes(length, "big")


def _ebml_int(eid, value):
    body = b""
    if value:
        n = (value.bit_length() + 7) // 8
        body = value.to_bytes(n, "big")
    return _ebml_id(eid) + _ebml_size(len(body)) + body


def _ebml_float(eid, value):
    return _ebml_id(eid) + _ebml_size(8) + struct.pack(">d", value)


def _ebml_ascii(eid, text):
    b = text.encode("ascii")
    return _ebml_id(eid) + _ebml_size(len(b)) + b


def _ebml_size(n):
    if n < 127:
        return bytes([0x80 | n])
    return (0x4000 | n).to_bytes(2, "big")


def make_mkv(width=64, height=48, default_duration_ns=40_000_000, codec="V_VP9"):
    """最小 MKV/WebM: Segment > Info(TimecodeScale, Duration) + Tracks > TrackEntry
    (DefaultDuration, Video(PixelWidth, PixelHeight), CodecID, MaxBlockAdditionID)"""
    video = (_ebml_int(0xB0, width) + _ebml_int(0xBA, height))
    track = (_ebml_int(0x23E383, default_duration_ns) +
             _ebml_int(0x83, 1) +  # TrackType=video
             (_ebml_id(0xE0) + _ebml_size(len(video)) + video) +
             _ebml_ascii(0x86, codec) +
             _ebml_int(0x55EE, 1))
    tracks = (_ebml_id(0x1654AE6B) + _ebml_size(len(track)) + track)
    # Segment Duration 需要元素 ID 0x4489 在 Info 内
    duration = _ebml_float(0x4489, 12.0)
    timescale = _ebml_int(0x2AD7B1, 1_000_000)
    info = (_ebml_id(0x1549A966) + _ebml_size(len(duration) + len(timescale)) +
            timescale + duration)
    seg_body = info + tracks
    seg = _ebml_id(0x18538067) + _ebml_size(len(seg_body)) + seg_body
    head = b"\x1a\x45\xdf\xa3" + _ebml_size(0) + b"\x42\x82\x88webm"  # EBML 头(简化)
    return head + seg
