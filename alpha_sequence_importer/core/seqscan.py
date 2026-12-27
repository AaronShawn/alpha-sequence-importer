"""把一组文件归类为: 序列(SEQ) / 静帧(STILL) / 视频(VIDEO)。

帧号映射规则(已在 Blender 5.2/4.5 实证): Blender 按文件编号(而非列表下标)映射,
frame_offset = 首帧编号 - frame_start 时, 时间轴帧 t 显示编号为 t + offset 的文件。
因此断档的序列不会漂移, 但缺失编号的帧会显示占位色——必须警告。
"""

import os
import re
from . import consts
from .utils import natural_key, is_png_apng, png_is_interlaced

NAME_RE = re.compile(r"^(?P<pre>.*?)(?P<num>\d+)?(?P<suf>[^0-9]*)$")


class Entry:
    __slots__ = ("kind", "directory", "files", "numbers", "pad", "gaps",
                 "name_hint", "ext", "apng_frames")

    def __init__(self, kind, directory, files, numbers=None, pad=0,
                 gaps=None, name_hint="", ext="", apng_frames=0):
        self.kind = kind            # 'SEQ' | 'STILL' | 'VIDEO'
        self.directory = directory
        self.files = files          # 有序完整路径
        self.numbers = numbers or []
        self.pad = pad
        self.gaps = gaps or []      # 缺失的编号列表
        self.name_hint = name_hint or "plane"
        self.ext = ext
        self.apng_frames = apng_frames

    @property
    def frame_count(self):
        return len(self.files)

    @property
    def first_path(self):
        return self.files[0]

    @property
    def frame_duration(self):
        if self.kind == 'VIDEO' and self.apng_frames:
            return self.apng_frames
        return max(1, len(self.files))

    @property
    def frame_offset(self):
        """官方公式: 首帧编号 - 时间轴起始帧(默认1)。静帧/视频为 0。"""
        if self.kind == 'SEQ' and self.numbers:
            return self.numbers[0] - 1
        return 0


def parse_name(filename):
    """'shot_0001_v2.png' -> ('shot_', 1, 4, '_v2', '.png')"""
    base, ext = os.path.splitext(filename)
    m = NAME_RE.match(base)
    if not m or m.group("num") is None:
        return os.path.splitext(filename)[0], None, 0, "", ext
    num_str = m.group("num")
    return m.group("pre"), int(num_str), len(num_str), m.group("suf"), ext


def _name_hint(pre, suf, fallback):
    hint = (pre + suf).strip("_-. ")
    return hint or fallback


def _classify_ext(ext):
    e = ext.lower()
    if e in consts.VIDEO_EXTS:
        return 'VIDEO'
    if e in consts.IMAGE_EXTS or e in consts.IMAGE_NO_ALPHA_EXTS:
        return 'IMAGE'
    return None


def group_files(directory, filenames):
    """把文件名列表分组。返回 (entries, notes)。notes: (level, msg) 列表。

    分组键不含补位宽度: img_1..img_12 是一个序列(Blender 按文件编号映射,
    补位不影响顺序); 组内同一编号出现多种补位时只保留其一并提示。
    """
    notes = []
    groups = {}      # (pre, suf, ext) -> {number: filename}
    pads = {}        # (pre, suf, ext) -> {pad: count}
    singles = []     # 无编号文件
    for fn in filenames:
        pre, num, pad, suf, ext = parse_name(fn)
        kind = _classify_ext(ext)
        if kind is None:
            notes.append(('WARNING', "跳过不支持的文件类型: %s" % fn))
            continue
        if kind == 'VIDEO':
            singles.append(('VIDEO', fn, ext))
            continue
        if num is None:
            singles.append(('IMAGE', fn, ext))
            continue
        key = (pre, suf.lower(), ext.lower())
        groups.setdefault(key, {})[num] = fn
        pads.setdefault(key, {}).setdefault(pad, 0)
        pads[key][pad] += 1

    entries = []
    for (pre, suf, ext), nums in sorted(groups.items(), key=lambda kv: natural_key(kv[0][0] + kv[0][1])):
        numbers = sorted(nums.keys())
        files = [os.path.join(directory, nums[n]) for n in numbers]
        gaps = list(range(numbers[0], numbers[-1] + 1))
        gaps = [n for n in gaps if n not in nums]
        pad = max(pads[(pre, suf, ext)].items(), key=lambda kv: kv[1])[0]
        if len(pads[(pre, suf, ext)]) > 1:
            notes.append(('WARNING',
                          "[%s] 文件补位宽度不一致(%s)，按编号映射导入" %
                          (_name_hint(pre, suf, "?"), sorted(pads[(pre, suf, ext)].keys()))))
        hint = _name_hint(pre, suf, "sequence")
        if len(files) == 1:
            entries.append(Entry('STILL', directory, files, numbers, pad,
                                 name_hint=hint, ext=ext))
        else:
            entries.append(Entry('SEQ', directory, files, numbers, pad,
                                 gaps=gaps, name_hint=hint, ext=ext))
            if gaps:
                preview = ",".join(str(g) for g in gaps[:8])
                more = " ..." if len(gaps) > 8 else ""
                notes.append(('WARNING',
                              "序列 [%s] 缺少 %d 帧(编号 %s%s)，对应时间轴帧将显示占位色" %
                              (hint, len(gaps), preview, more)))

    # 单文件(静帧/视频/APNG)
    for kind, fn, ext in singles:
        full = os.path.join(directory, fn)
        if kind == 'IMAGE' and ext.lower() == ".png":
            is_apng, frames = is_png_apng(full)
            if is_apng:
                entries.append(Entry('VIDEO', directory, [full], name_hint=
                                     os.path.splitext(fn)[0], ext=ext,
                                     apng_frames=frames))
                continue
        entries.append(Entry('STILL' if kind == 'IMAGE' else 'VIDEO',
                             directory, [full],
                             name_hint=os.path.splitext(fn)[0], ext=ext))
    return entries, notes


def scan_folder(directory, import_stills=False, max_files=5000):
    """文件夹模式: 扫描目录(非递归)并分组。"""
    notes = []
    try:
        names = sorted(os.listdir(directory))
    except OSError as e:
        notes.append(('ERROR', "无法读取目录: %s (%s)" % (directory, e)))
        return [], notes
    if len(names) > max_files:
        notes.append(('WARNING', "目录文件数超过 %d，仅处理前 %d 个" % (max_files, max_files)))
        names = names[:max_files]
    entries, notes2 = group_files(directory, names)
    notes.extend(notes2)
    if not import_stills:
        entries = [e for e in entries if e.kind != 'STILL']
    return entries, notes


def entries_from_selection(directory, filenames, expand_single=True):
    """选择模式: 仅处理选中的文件。

    expand_single: 只选中序列中的一帧时(README 承诺"选任意一帧即可"),
    自动把同目录下同前缀/同后缀/同扩展名的编号兄弟帧一并纳入; 这样单帧选择
    得到的是完整序列而不是一张静态平面(STILL)。
    """
    names = list(filenames)
    notes = []
    if expand_single:
        selected = {n.lower() for n in names}
        try:
            all_names = os.listdir(directory)
        except OSError:
            all_names = []
        added = []
        for fn in names:
            pre, num, pad, suf, ext = parse_name(fn)
            if num is None or _classify_ext(ext) != 'IMAGE':
                continue
            for cand in all_names:
                if cand.lower() in selected:
                    continue
                cpre, cnum, cpad, csuf, cext = parse_name(cand)
                if (cnum is not None and cpre == pre and cext.lower() == ext.lower()
                        and csuf.lower() == suf.lower()):
                    if cand not in added:
                        added.append(cand)
        if added:
            names.extend(sorted(added, key=natural_key))
            pre, _num, _pad, suf, _ext = parse_name(names[0])
            notes.append(('WARNING', "只选中了序列 [%s] 的 1 帧，已自动补齐同目录的其它 %d 帧" %
                          (_name_hint(pre, suf, "sequence"), len(added))))
    entries, notes2 = group_files(directory, names)
    notes.extend(notes2)
    return entries, notes


def validate_entry(entry):
    """导入前最后校验，返回 notes。"""
    notes = []
    if entry.kind == 'SEQ':
        first = entry.first_path
        if png_is_interlaced(first):
            notes.append(('WARNING',
                          "序列 [%s] 的 PNG 为 Adam7 交错格式，Blender 无法读取，"
                          "请重新导出为非交错 PNG" % entry.name_hint))
        if not os.path.exists(first):
            notes.append(('ERROR', "文件不存在: %s" % first))
    elif entry.kind == 'VIDEO':
        if entry.ext.lower() == ".gif":
            notes.append(('WARNING',
                          "GIF 只有 1 位透明(全透/全不透)，效果有限；"
                          "建议转用 WebM(VP9) 或 APNG"))
    return notes
