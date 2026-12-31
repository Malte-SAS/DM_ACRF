"""按文件内容识别旧版二进制 DOC 与 OOXML DOCX，不依赖扩展名。"""

from __future__ import annotations

import hashlib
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


def detect_format(data: bytes, filename: str) -> FormatInfo:
    """根据魔数与 OOXML 包结构判定格式；扩展名只用于一致性标记。"""
    digest = sha256_bytes(data)
    ext = Path(filename).suffix.lower().lstrip(".")
    if data.startswith(OLE2_MAGIC):
        return FormatInfo(
            detected=FORMAT_DOC,
            extension=ext,
            extension_matches=ext == "doc",
            sha256=digest,
            size=len(data),
            reason="OLE2 compound file magic D0CF11E0A1B11AE1",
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
