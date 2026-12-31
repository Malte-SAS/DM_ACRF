"""按文件内容识别旧版二进制 DOC 与 OOXML DOCX，不依赖扩展名。

DOC 识别在调用任何转换器之前完成 OLE2/CFB 容器与 Word 二进制结构校验
（目录链、FAT/miniFAT、WordDocument 流、FIB wIdent/nFib 与表流），
避免把截断文件或非 Word 的 OLE 文件误报为“缺少转换器”。
"""

from __future__ import annotations

import hashlib
import struct
import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

FORMAT_DOC = "DOC"
FORMAT_DOCX = "DOCX"
FORMAT_CORRUPT = "CORRUPT"

OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGIC = b"PK\x03\x04"
DOCX_CONTENT_TYPES = "[Content_Types].xml"
DOCX_MAIN_PART = "word/document.xml"

_OLE_HEADER_SIZE = 512
_OLE_FREESECT = 0xFFFFFFFF
_OLE_ENDOFCHAIN = 0xFFFFFFFE
_OLE_FATSECT = 0xFFFFFFFD
_OLE_DIFSECT = 0xFFFFFFFC
_WORD_IDENT = 0xA5EC
_WORD_NFIB_MIN = 0x00C1
_WORD_NFIB_MAX = 0x0FFF
_WORD_FIB_BASE_SIZE = 32
_WORD_FLAG_WHICH_TABLE = 0x0200


class _OleFormatError(ValueError):
    """OLE2/CFB 容器或 Word 二进制文档结构校验失败。"""


@dataclass(frozen=True)
class FormatInfo:
    """单次识别结果；sha256 为输入原件字节摘要，全程只读。"""

    detected: str
    extension: str
    extension_matches: bool
    sha256: str
    size: int
    reason: str

    def to_dict(self) -> dict:
        return {
            "detected": self.detected,
            "extension": self.extension,
            "extension_matches": self.extension_matches,
            "sha256": self.sha256,
            "size": self.size,
            "reason": self.reason,
        }


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def _u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def _read_chain(start: int, table: list[int], total_sectors: int, label: str) -> list[int]:
    """沿 FAT/miniFAT 读取扇区链，检测越界、非法特殊值与环。"""
    chain: list[int] = []
    seen: set[int] = set()
    cur = start
    while cur != _OLE_ENDOFCHAIN:
        if cur in (_OLE_FREESECT, _OLE_FATSECT, _OLE_DIFSECT) or cur >= total_sectors:
            raise _OleFormatError(f"invalid sector 0x{cur:08X} in {label} chain")
        if cur in seen:
            raise _OleFormatError(f"cycle in {label} chain at sector {cur}")
        if cur >= len(table):
            raise _OleFormatError(f"{label} chain sector {cur} beyond table")
        seen.add(cur)
        chain.append(cur)
        cur = table[cur]
    return chain


def _validate_ole_doc(data: bytes) -> str:
    """校验 CFB 容器与 Word 二进制文档结构；通过返回说明，失败抛 _OleFormatError。"""
    if len(data) < _OLE_HEADER_SIZE:
        raise _OleFormatError(f"truncated OLE2 header: {len(data)} bytes < {_OLE_HEADER_SIZE}")
    try:
        major = _u16(data, 26)
        byte_order = _u16(data, 28)
        sector_shift = _u16(data, 30)
        mini_shift = _u16(data, 32)
        num_fat = _u32(data, 44)
        first_dir = _u32(data, 48)
        mini_cutoff = _u32(data, 56)
        first_minifat = _u32(data, 60)
        num_minifat = _u32(data, 64)
        first_difat = _u32(data, 68)
        num_difat = _u32(data, 72)
    except struct.error as exc:
        raise _OleFormatError(f"truncated OLE2 header: {exc}") from exc

    if byte_order != 0xFFFE:
        raise _OleFormatError(f"invalid OLE2 byte order 0x{byte_order:04X}")
    expected_shift = {3: 9, 4: 12}.get(major)
    if expected_shift is None:
        raise _OleFormatError(f"unsupported OLE2 major version {major}")
    if sector_shift != expected_shift or mini_shift != 6 or mini_cutoff != 4096:
        raise _OleFormatError(
            f"invalid OLE2 sector parameters: shift={sector_shift}, "
            f"mini_shift={mini_shift}, cutoff={mini_cutoff}"
        )
    sector_size = 1 << sector_shift
    if len(data) < sector_size * 2 or len(data) % sector_size != 0:
        raise _OleFormatError(
            f"OLE2 container truncated or not sector aligned: size={len(data)}, sector={sector_size}"
        )
    total_sectors = len(data) // sector_size - 1
    if num_fat == 0 or num_fat > total_sectors:
        raise _OleFormatError(f"invalid FAT sector count {num_fat}")
    if first_dir >= total_sectors:
        raise _OleFormatError(f"directory sector {first_dir} out of range")

    per_sector = sector_size // 4
    difat_entries = struct.unpack_from("<109I", data, 76)
    fat_ids = [sid for sid in difat_entries if sid != _OLE_FREESECT]
    visited_difat: set[int] = set()
    cur = first_difat
    while cur not in (_OLE_ENDOFCHAIN, _OLE_FREESECT):
        if cur >= total_sectors or cur in visited_difat:
            raise _OleFormatError(f"invalid DIFAT sector chain at {cur}")
        visited_difat.add(cur)
        entries = struct.unpack_from(f"<{per_sector}I", data, (cur + 1) * sector_size)
        fat_ids.extend(sid for sid in entries[:-1] if sid != _OLE_FREESECT)
        cur = entries[-1]
    if len(visited_difat) != num_difat:
        raise _OleFormatError(
            f"DIFAT sector count mismatch: header={num_difat}, chain={len(visited_difat)}"
        )
    if len(fat_ids) != num_fat or len(set(fat_ids)) != num_fat:
        raise _OleFormatError(f"FAT sector list mismatch: header={num_fat}, found={len(fat_ids)}")
    if any(sid >= total_sectors for sid in fat_ids):
        raise _OleFormatError("FAT sector id out of range")

    fat: list[int] = []
    for sid in fat_ids:
        fat.extend(struct.unpack_from(f"<{per_sector}I", data, (sid + 1) * sector_size))

    dir_chain = _read_chain(first_dir, fat, total_sectors, "directory")
    dir_bytes = b"".join(
        data[(sid + 1) * sector_size : (sid + 2) * sector_size] for sid in dir_chain
    )
    entries = [dir_bytes[i : i + 128] for i in range(0, len(dir_bytes) - 127, 128)]
    if not entries or entries[0][66] != 5:
        raise _OleFormatError("first directory entry is not the CFB root")

    root_start = _u32(entries[0], 116)
    root_low = _u32(entries[0], 120)
    root_high = _u32(entries[0], 124)
    if major == 3 and root_high != 0:
        raise _OleFormatError("root mini stream has non-zero size high word")
    root_size = root_low | (root_high << 32) if major == 4 else root_low

    streams: dict[str, tuple[int, int]] = {}
    for raw in entries:
        obj_type = raw[66]
        if obj_type == 0:
            continue
        if obj_type not in (1, 2, 5):
            raise _OleFormatError(f"invalid directory object type {obj_type}")
        name_len = _u16(raw, 64)
        if name_len < 2 or name_len > 64 or name_len % 2:
            raise _OleFormatError(f"invalid directory name length {name_len}")
        if raw[name_len - 2 : name_len] != b"\x00\x00":
            raise _OleFormatError("directory name is not null terminated")
        try:
            name = raw[: name_len - 2].decode("utf-16-le", "strict")
        except UnicodeDecodeError as exc:
            raise _OleFormatError(f"invalid UTF-16 directory name: {exc}") from exc
        if obj_type != 2:
            continue
        low = _u32(raw, 120)
        high = _u32(raw, 124)
        if major == 3 and high != 0:
            raise _OleFormatError(f"stream {name!r} has non-zero size high word")
        size = low | (high << 32) if major == 4 else low
        key = name.lower()
        if key in streams:
            raise _OleFormatError(f"duplicate stream name {name!r}")
        streams[key] = (_u32(raw, 116), size)

    minifat: list[int] | None = None
    mini_stream: bytes | None = None
    has_minifat_chain = first_minifat not in (_OLE_ENDOFCHAIN, _OLE_FREESECT)
    if has_minifat_chain != bool(num_minifat):
        raise _OleFormatError(
            f"mini FAT header inconsistent: first={first_minifat}, count={num_minifat}"
        )
    if has_minifat_chain:
        minifat_sectors = _read_chain(first_minifat, fat, total_sectors, "mini FAT")
        if len(minifat_sectors) < num_minifat:
            raise _OleFormatError(f"mini FAT chain shorter than declared {num_minifat}")
        minifat = []
        for sid in minifat_sectors:
            minifat.extend(struct.unpack_from(f"<{per_sector}I", data, (sid + 1) * sector_size))
        if root_size > len(data):
            raise _OleFormatError(f"mini stream size {root_size} exceeds file size")
        if root_start in (_OLE_ENDOFCHAIN, _OLE_FREESECT):
            if root_size:
                raise _OleFormatError("mini stream has size but no sectors")
            mini_stream = b""
        else:
            root_chain = _read_chain(root_start, fat, total_sectors, "mini stream")
            root_bytes = b"".join(
                data[(sid + 1) * sector_size : (sid + 2) * sector_size] for sid in root_chain
            )
            if root_size > len(root_bytes):
                raise _OleFormatError("mini stream container truncated")
            mini_stream = root_bytes[:root_size]

    for key, (start, size) in streams.items():
        if size == 0:
            continue
        if size > len(data):
            raise _OleFormatError(f"stream {key!r} size {size} exceeds file size {len(data)}")
        if size < mini_cutoff:
            if minifat is None or mini_stream is None:
                raise _OleFormatError(f"mini stream {key!r} present but mini FAT is missing")
            need = (size + 63) // 64
            seen: set[int] = set()
            cur = start
            count = 0
            while cur != _OLE_ENDOFCHAIN:
                if cur >= len(minifat) or cur in seen:
                    raise _OleFormatError(f"invalid mini FAT chain for stream {key!r}")
                if (cur + 1) * 64 > len(mini_stream):
                    raise _OleFormatError(
                        f"mini stream sector for {key!r} beyond root mini stream"
                    )
                seen.add(cur)
                count += 1
                cur = minifat[cur]
            if count < need:
                raise _OleFormatError(f"mini stream {key!r} chain shorter than declared size")
        else:
            chain = _read_chain(start, fat, total_sectors, f"stream {key!r}")
            need = (size + sector_size - 1) // sector_size
            if len(chain) < need:
                raise _OleFormatError(f"stream {key!r} chain shorter than declared size")

    wd = streams.get("worddocument")
    if wd is None:
        raise _OleFormatError("OLE2 container has no WordDocument stream (not a Word binary document)")
    wd_start, wd_size = wd
    if wd_size < _WORD_FIB_BASE_SIZE:
        raise _OleFormatError(f"WordDocument stream too small for FIB ({wd_size} bytes)")

    if wd_size < mini_cutoff:
        if minifat is None or mini_stream is None:
            raise _OleFormatError("WordDocument mini stream present but mini FAT is missing")
        chunks: list[bytes] = []
        collected = 0
        cur = wd_start
        while collected < _WORD_FIB_BASE_SIZE:
            if cur >= len(minifat):
                raise _OleFormatError("WordDocument mini FAT chain out of range")
            offset = cur * 64
            chunks.append(mini_stream[offset : offset + 64])
            collected += 64
            cur = minifat[cur]
        fib = b"".join(chunks)[:_WORD_FIB_BASE_SIZE]
    else:
        chain = _read_chain(wd_start, fat, total_sectors, "WordDocument")
        fib = b"".join(
            data[(sid + 1) * sector_size : (sid + 2) * sector_size] for sid in chain
        )[:_WORD_FIB_BASE_SIZE]
    if len(fib) < _WORD_FIB_BASE_SIZE:
        raise _OleFormatError("WordDocument FIB truncated")
    w_ident, n_fib, _unused, _lid, _pn_next, flags = struct.unpack_from("<6H", fib, 0)
    if w_ident != _WORD_IDENT:
        raise _OleFormatError(f"WordDocument FIB wIdent 0x{w_ident:04X} != 0x{_WORD_IDENT:04X}")
    if not (_WORD_NFIB_MIN <= n_fib <= _WORD_NFIB_MAX):
        raise _OleFormatError(f"WordDocument FIB nFib 0x{n_fib:04X} out of supported range")
    table_key = "1table" if flags & _WORD_FLAG_WHICH_TABLE else "0table"
    table_label = "1Table" if flags & _WORD_FLAG_WHICH_TABLE else "0Table"
    if table_key not in streams:
        raise _OleFormatError(
            f"Word document missing {table_label} stream indicated by FIB flags 0x{flags:04X}"
        )
    return (
        f"OLE2 compound file with WordDocument FIB "
        f"(wIdent=0xA5EC, nFib=0x{n_fib:04X}, table={table_label})"
    )


def detect_format(data: bytes, filename: str) -> FormatInfo:
    """根据内容判定格式；扩展名只用于一致性标记。

    旧版 DOC 必须同时通过 CFB 容器完整性与 Word FIB/表流校验，
    仅含 OLE2 魔数的截断文件或非 Word OLE 文件一律判为 CORRUPT。
    """
    digest = sha256_bytes(data)
    ext = Path(filename).suffix.lower().lstrip(".")
    if data.startswith(OLE2_MAGIC):
        try:
            detail = _validate_ole_doc(data)
        except _OleFormatError as exc:
            return FormatInfo(
                detected=FORMAT_CORRUPT,
                extension=ext,
                extension_matches=False,
                sha256=digest,
                size=len(data),
                reason=f"invalid Word binary document: {exc}",
            )
        except (struct.error, IndexError, ValueError) as exc:
            return FormatInfo(
                detected=FORMAT_CORRUPT,
                extension=ext,
                extension_matches=False,
                sha256=digest,
                size=len(data),
                reason=f"invalid Word binary document: {type(exc).__name__}: {exc}",
            )
        return FormatInfo(
            detected=FORMAT_DOC,
            extension=ext,
            extension_matches=ext == "doc",
            sha256=digest,
            size=len(data),
            reason=detail,
        )
    if data.startswith(ZIP_MAGIC):
        try:
            with zipfile.ZipFile(BytesIO(data)) as archive:
                names = set(archive.namelist())
                if DOCX_CONTENT_TYPES not in names or DOCX_MAIN_PART not in names:
                    return FormatInfo(
                        detected=FORMAT_CORRUPT,
                        extension=ext,
                        extension_matches=False,
                        sha256=digest,
                        size=len(data),
                        reason="ZIP package missing Word OOXML parts",
                    )
                archive.read(DOCX_MAIN_PART)
                archive.read(DOCX_CONTENT_TYPES)
            return FormatInfo(
                detected=FORMAT_DOCX,
                extension=ext,
                extension_matches=ext == "docx",
                sha256=digest,
                size=len(data),
                reason="ZIP package with [Content_Types].xml and word/document.xml",
            )
        except (zipfile.BadZipFile, OSError, RuntimeError, KeyError) as exc:
            return FormatInfo(
                detected=FORMAT_CORRUPT,
                extension=ext,
                extension_matches=False,
                sha256=digest,
                size=len(data),
                reason=f"invalid OOXML package: {type(exc).__name__}: {exc}",
            )
    return FormatInfo(
        detected=FORMAT_CORRUPT,
        extension=ext,
        extension_matches=False,
        sha256=digest,
        size=len(data),
        reason="neither OLE2 DOC nor OOXML DOCX magic",
    )
