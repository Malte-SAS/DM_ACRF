"""Room 04 合成输入生成器（04-A）。

只使用本地合成 DOCX 与本机 Word COM 生成旧版二进制 DOC；
生成前后核对原件 SHA-256，输出 samples.json 记录生成步骤与依赖版本。
"""

from __future__ import annotations

import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evidence" / "04" / "samples"
TMP = ROOT / ".tmp" / "word_samples"

_WORD_SAVE_PS = r"""
param([string]$InPath, [string]$OutPath, [int]$Format)
$ErrorActionPreference = 'Stop'
$OutputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$word = $null
$doc = $null
$newPids = @()
try {
  $word = New-Object -ComObject Word.Application
  $word.Visible = $false
  $word.DisplayAlerts = 0
  $word.AutomationSecurity = 3
  $version = [string]$word.Version
  $after = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
  $newPids = @($after | Where-Object { $before -notcontains $_ })
  $doc = $word.Documents.Open($InPath, $false, $true)
  $doc.SaveAs2($OutPath, $Format)
  Write-Output ("WORD_VERSION=" + $version)
}
finally {
  if ($doc -ne $null) { try { $doc.Close(0) } catch {} }
  if ($word -ne $null) {
    try { $word.Quit(0) } catch {}
    try { [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null } catch {}
  }
  [GC]::Collect()
  [GC]::WaitForPendingFinalizers()
  foreach ($np in $newPids) {
    try {
      $p = Get-Process -Id $np -ErrorAction Stop
      if ($p.ProcessName -eq 'WINWORD' -and [string]::IsNullOrWhiteSpace($p.MainWindowTitle)) {
        Stop-Process -Id $np -Force -Confirm:$false -ErrorAction Stop
      }
    } catch {}
  }
}
"""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def build_minimal_ole(streams: dict[str, bytes]) -> bytes:
    """构造结构合法的极简 OLE2/CFB 文件（单 FAT + 单目录扇区，供非 Word OLE 反例使用）。"""
    sector = 512

    def pad(payload: bytes) -> bytes:
        size = max(4096, ((len(payload) + sector - 1) // sector) * sector)
        return payload + b"\x00" * (size - len(payload))

    padded = [(name, pad(payload)) for name, payload in streams.items()]
    fat = [0xFFFFFFFD, 0xFFFFFFFE]  # sector 0 = FAT, sector 1 = directory
    starts: list[int] = []
    cursor = 2
    for _name, blob in padded:
        count = len(blob) // sector
        if cursor + count > 128:
            raise ValueError("sample too large for a single FAT sector")
        starts.append(cursor)
        for i in range(count):
            fat.append(0xFFFFFFFE if i == count - 1 else cursor + i + 1)
        cursor += count
    fat.extend([0xFFFFFFFF] * (128 - len(fat)))
    fat_bytes = struct.pack("<128I", *fat)

    def entry(name: str, obj_type: int, start: int, size: int, right: int = 0xFFFFFFFF) -> bytes:
        raw = bytearray(128)
        encoded = name.encode("utf-16-le") + b"\x00\x00"
        raw[: len(encoded)] = encoded
        struct.pack_into("<H", raw, 64, len(encoded))
        raw[66] = obj_type
        raw[67] = 1
        struct.pack_into("<III", raw, 68, 0xFFFFFFFF, right, 0xFFFFFFFF)
        struct.pack_into("<II", raw, 116, start, size)
        return bytes(raw)

    root = bytearray(entry("Root Entry", 5, 0xFFFFFFFE, 0))
    struct.pack_into("<I", root, 76, 1 if padded else 0xFFFFFFFF)
    entries = [bytes(root)]
    for idx, ((name, blob), start) in enumerate(zip(padded, starts)):
        right = idx + 2 if idx + 1 < len(padded) else 0xFFFFFFFF
        entries.append(entry(name, 2, start, len(blob), right=right))
    dir_bytes = b"".join(entries) + b"\x00" * (sector - 128 * len(entries))

    header = bytearray(512)
    header[:8] = _OLE_MAGIC
    struct.pack_into("<HHHHH", header, 24, 0x003E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<I", header, 40, 0)
    struct.pack_into("<I", header, 44, 1)
    struct.pack_into("<I", header, 48, 1)
    struct.pack_into("<I", header, 56, 4096)
    struct.pack_into("<I", header, 60, 0xFFFFFFFE)
    struct.pack_into("<I", header, 68, 0xFFFFFFFE)
    struct.pack_into("<I", header, 72, 0)
    struct.pack_into("<109I", header, 76, 0, *([0xFFFFFFFF] * 108))
    return bytes(header) + fat_bytes + dir_bytes + b"".join(blob for _n, blob in padded)


def build_docx() -> bytes:
    """合成同内容 DOCX：合并表头、访视、体重（kg）、是否用药（是/否）。"""
    doc = Document()
    doc.add_paragraph("表单：体格检查", style="Heading 1")
    doc.add_paragraph("筛选期")
    table = doc.add_table(rows=4, cols=4)
    table.style = "Table Grid"
    merged = table.rows[0].cells[1].merge(table.rows[0].cells[3])
    merged.text = "访视评估"
    header = ["检查项目", "筛选期", "基线期", "治疗结束"]
    for col, text in enumerate(header):
        table.rows[1].cells[col].text = text
    for row_idx, label in enumerate(("体重（kg）", "是否用药 ○是 ○否"), start=2):
        table.rows[row_idx].cells[0].text = label
        for col in range(1, 4):
            table.rows[row_idx].cells[col].text = "___" if row_idx == 2 else ""
    from io import BytesIO

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def word_save_as(data: bytes, src_name: str, dst_path: Path, fmt: int) -> dict:
    """通过 Word COM 在本机临时目录另存为指定二进制格式，不触碰原始字节。"""
    if os.name != "nt":
        raise RuntimeError("Word COM requires Windows")
    work = TMP / f"word_{sha(data)[:10]}"
    work.mkdir(parents=True, exist_ok=True)
    src = work / src_name
    src.write_bytes(data)
    before = sha(data)
    script = work / "word_save.ps1"
    script.write_text(_WORD_SAVE_PS, encoding="ascii")
    cmd = [
        "powershell",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        str(src),
        str(dst_path),
        str(fmt),
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=90, check=False)
    if proc.returncode != 0 or not dst_path.is_file():
        raise RuntimeError(
            f"Word COM save failed ({proc.returncode}): "
            + (proc.stderr or proc.stdout or b"").decode("utf-8", "replace")
        )
    version = "unknown"
    for line in (proc.stdout or b"").decode("utf-8", "replace").splitlines():
        if line.startswith("WORD_VERSION="):
            version = line.split("=", 1)[1].strip()
    assert sha(data) == before, "source byte digest changed during COM save"
    return {"converter": "word-com", "version": version, "format": fmt, "input_sha256": before}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    docx_bytes = build_docx()
    docx_path = OUT / "sample_crf.docx"
    docx_path.write_bytes(docx_bytes)

    doc_path = OUT / "sample_crf.doc"
    com_info = word_save_as(docx_bytes, "sample_crf.docx", doc_path, 0)  # 0=wdFormatDocument97
    doc_bytes = doc_path.read_bytes()

    swapped_doc = OUT / "sample_crf_swapped.doc"
    swapped_doc.write_bytes(docx_bytes)
    swapped_docx = OUT / "sample_crf_swapped.docx"
    swapped_docx.write_bytes(doc_bytes)

    corrupt_docx = OUT / "corrupt.docx"
    corrupt_docx.write_bytes(b"PK\x03\x04" + b"\x00" * 24 + b"truncated-ooxml-without-parts")
    corrupt_doc = OUT / "corrupt.doc"
    corrupt_doc.write_bytes(
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
        + bytes(range(256)) * 4
        + b"CORRUPT_OLE2_SECTOR_TABLE"
    )

    # R04-01 反例：截断 OLE（仅魔数 / 真实 DOC 截断）与非 Word 的合法 OLE 容器
    truncated_magic = OUT / "truncated_magic.doc"
    truncated_magic.write_bytes(_OLE_MAGIC)
    truncated_partial = OUT / "truncated_partial.doc"
    truncated_partial.write_bytes(doc_bytes[:2048])
    nonword_ole = OUT / "nonword_ole.doc"
    nonword_ole.write_bytes(build_minimal_ole({"Workbook": b"non-word ole payload"}))

    files = {}
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name != "samples.json":
            files[path.name] = {
                "sha256": sha(path.read_bytes()),
                "size": path.stat().st_size,
                "source": "synthetic"
                if path.name.startswith(("sample_crf", "corrupt", "truncated", "nonword"))
                else "unknown",
            }
    meta = {
        "schema": "dm-acrf/import-word/samples/1.0",
        "generation_steps": [
            "python-docx 合成 sample_crf.docx（合并表头 gridSpan=3、访视筛选期、体重（kg）、是否用药 ○是 ○否）",
            "本机 Word COM 只读打开临时副本并 SaveAs2 Format=0 生成 sample_crf.doc（Word 97-2003 二进制 DOC）",
            "互换扩展名生成 sample_crf_swapped.doc / sample_crf_swapped.docx（字节不变）",
            "构造 corrupt.docx（ZIP 魔数但无 OOXML 部件）与 corrupt.doc（OLE2 魔数但截断）",
            "R04-01 构造 truncated_magic.doc（仅 8 字节 OLE2 魔数）、truncated_partial.doc（合法 DOC 截断至 2048 字节）、nonword_ole.doc（合法 OLE2 容器仅含 Workbook 流，非 Word 文档）",
            "逐一记录 SHA-256；生成前后核对源字节哈希不变",
        ],
        "dependencies": {
            "python": sys.version.split()[0],
            "python-docx": getattr(__import__("docx"), "__version__", "unknown"),
            "word_com": com_info,
        },
        "files": files,
    }
    (OUT / "samples.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
