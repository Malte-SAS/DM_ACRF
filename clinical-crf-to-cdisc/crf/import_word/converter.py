"""本地 DOC→DOCX 转换器发现与隔离执行。

设计约束：
- 原件只读：转换器只接收原件字节，输入副本写入独立临时目录，绝不原地保存。
- 进程隔离与超时：子进程在独立 workdir 执行，超时立即终止并归入明确错误类别。
- 可注入：测试与审核可用 ScriptedConverter 模拟成功、超时、缺转换器与损坏产出。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .detect import FORMAT_DOCX, detect_format, sha256_bytes

CONVERTER_ENV = "DM_ACRF_DOC_CONVERTER"


class MissingConverterError(RuntimeError):
    pass


class ConverterTimeoutError(RuntimeError):
    pass


class ConversionFailedError(RuntimeError):
    pass


@dataclass(frozen=True)
class ConverterInfo:
    name: str
    kind: str
    version: str
    command: str

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "version": self.version,
            "command": self.command,
        }


@dataclass(frozen=True)
class ConversionOutput:
    docx_bytes: bytes
    converted_sha256: str
    converter: ConverterInfo
    elapsed_ms: int
    converted_filename: str = "converted.docx"

    def to_dict(self) -> dict:
        return {
            "converter": self.converter.to_dict(),
            "converted_sha256": self.converted_sha256,
            "converted_filename": self.converted_filename,
            "elapsed_ms": self.elapsed_ms,
        }


class Converter:
    """转换器基类；子类在独立 workdir 内产出 DOCX 字节。"""

    info: ConverterInfo

    def convert(self, doc_bytes: bytes, workdir: Path, timeout: float) -> ConversionOutput:
        raise NotImplementedError


class LibreOfficeConverter(Converter):
    """调用本机 LibreOffice/soffice headless 转换，使用独立 UserInstallation。"""

    def __init__(self, executable: str):
        self.info = ConverterInfo(
            name="libreoffice",
            kind="soffice",
            version=_tool_version([executable, "--version"]),
            command=executable,
        )
        self.executable = executable

    def convert(self, doc_bytes: bytes, workdir: Path, timeout: float) -> ConversionOutput:
        started = time.monotonic()
        in_dir = workdir / "input"
        out_dir = workdir / "output"
        profile = workdir / "lo_profile"
        in_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        in_path = in_dir / "source.doc"
        in_path.write_bytes(doc_bytes)
        cmd = [
            self.executable,
            f"-env:UserInstallation=file:///{profile.as_posix().lstrip('/')}",
            "--headless",
            "--norestore",
            "--nodefault",
            "--nolockcheck",
            "--convert-to",
            "docx:MS Word 2007 XML",
            "--outdir",
            str(out_dir),
            str(in_path),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ConverterTimeoutError(f"LibreOffice conversion timed out after {timeout}s") from exc
        except OSError as exc:
            raise ConversionFailedError(f"LibreOffice launch failed: {exc}") from exc
        if proc.returncode != 0:
            raise ConversionFailedError(
                f"LibreOffice exit {proc.returncode}: "
                + (proc.stderr or proc.stdout or b"").decode("utf-8", "replace").strip()
            )
        out_path = out_dir / "source.docx"
        if not out_path.is_file():
            raise ConversionFailedError("LibreOffice produced no DOCX output")
        data = out_path.read_bytes()
        if detect_format(data, out_path.name).detected != FORMAT_DOCX:
            raise ConversionFailedError("LibreOffice output is not a valid DOCX package")
        return ConversionOutput(
            docx_bytes=data,
            converted_sha256=sha256_bytes(data),
            converter=self.info,
            elapsed_ms=int((time.monotonic() - started) * 1000),
            converted_filename=out_path.name,
        )


_WORD_COM_PS = r"""
param([string]$InPath, [string]$OutPath)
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
  $doc.SaveAs2($OutPath, 16)
  Write-Output ("CONVERTER_VERSION=" + $version)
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


class WordComConverter(Converter):
    """Windows 本机 Word COM 隔离转换；只读打开临时副本，禁用宏与弹窗。"""

    def __init__(self, version: str = "16.0", executable: str = "WINWORD.EXE"):
        self.info = ConverterInfo(
            name="word-com",
            kind="word_com",
            version=version,
            command=executable,
        )

    def convert(self, doc_bytes: bytes, workdir: Path, timeout: float) -> ConversionOutput:
        started = time.monotonic()
        in_dir = workdir / "input"
        out_dir = workdir / "output"
        in_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        in_path = in_dir / "source.doc"
        out_path = out_dir / "converted.docx"
        in_path.write_bytes(doc_bytes)
        script = workdir / "word_com.ps1"
        script.write_text(_WORD_COM_PS, encoding="ascii")
        cmd = [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            str(in_path),
            str(out_path),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ConverterTimeoutError(f"Word COM conversion timed out after {timeout}s") from exc
        except OSError as exc:
            raise ConversionFailedError(f"Word COM launch failed: {exc}") from exc
        if proc.returncode != 0 or not out_path.is_file():
            raise ConversionFailedError(
                f"Word COM conversion failed (exit {proc.returncode}): "
                + (proc.stderr or proc.stdout or b"").decode("utf-8", "replace").strip()
            )
        data = out_path.read_bytes()
        if detect_format(data, out_path.name).detected != FORMAT_DOCX:
            raise ConversionFailedError("Word COM output is not a valid DOCX package")
        version = self.info.version
        for line in (proc.stdout or b"").decode("utf-8", "replace").splitlines():
            if line.startswith("CONVERTER_VERSION="):
                version = line.split("=", 1)[1].strip()
        info = ConverterInfo(self.info.name, self.info.kind, version, self.info.command)
        return ConversionOutput(
            docx_bytes=data,
            converted_sha256=sha256_bytes(data),
            converter=info,
            elapsed_ms=int((time.monotonic() - started) * 1000),
            converted_filename=out_path.name,
        )


class ScriptedConverter(Converter):
    """测试/审核专用可注入转换器。

    action:
      - "ok": 返回 payload_bytes（默认输出空 DOCX，需提供同内容 DOCX 字节）
      - "timeout": 抛 ConverterTimeoutError
      - "missing": 抛 MissingConverterError
      - "corrupt": 返回损坏字节
    """

    def __init__(
        self,
        action: str,
        payload_bytes: bytes | None = None,
        info: ConverterInfo | None = None,
        delay: float = 0.0,
    ):
        self.action = action
        self.payload_bytes = payload_bytes or b""
        self.delay = delay
        self.info = info or ConverterInfo("scripted", "simulated", "1.0", f"scripted:{action}")
        self.calls: list[dict] = []

    def convert(self, doc_bytes: bytes, workdir: Path, timeout: float) -> ConversionOutput:
        started = time.monotonic()
        self.calls.append({"input_sha256": sha256_bytes(doc_bytes), "workdir": str(workdir)})
        if self.delay:
            time.sleep(self.delay)
        if self.action == "timeout":
            raise ConverterTimeoutError(f"simulated timeout after {timeout}s")
        if self.action == "missing":
            raise MissingConverterError("simulated missing converter")
        if self.action == "corrupt":
            data = self.payload_bytes or b"not-a-docx"
            return ConversionOutput(
                docx_bytes=data,
                converted_sha256=sha256_bytes(data),
                converter=self.info,
                elapsed_ms=int((time.monotonic() - started) * 1000),
            )
        if self.action != "ok":
            raise ConversionFailedError(f"unknown scripted action: {self.action}")
        in_dir = workdir / "input"
        in_dir.mkdir(parents=True, exist_ok=True)
        (in_dir / "source.doc").write_bytes(doc_bytes)
        data = self.payload_bytes
        if detect_format(data, "converted.docx").detected != FORMAT_DOCX:
            raise ConversionFailedError("scripted converter did not provide a valid DOCX payload")
        return ConversionOutput(
            docx_bytes=data,
            converted_sha256=sha256_bytes(data),
            converter=self.info,
            elapsed_ms=int((time.monotonic() - started) * 1000),
        )


def _tool_version(cmd: list[str]) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=5, check=False)
        text = (proc.stdout or proc.stderr or b"").decode("utf-8", "replace").strip()
        return text.splitlines()[0] if text else "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"


def _word_com_available() -> WordComConverter | None:
    if os.name != "nt":
        return None
    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Microsoft Office/root/Office16/WINWORD.EXE",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Microsoft Office/root/Office16/WINWORD.EXE",
    ]
    for path in candidates:
        if path.is_file():
            return WordComConverter(executable=str(path))
    return None


def discover_converter() -> Converter | None:
    """按显式环境变量 → LibreOffice PATH → Windows Word COM 的顺序发现转换器。"""
    override = os.environ.get(CONVERTER_ENV, "").strip()
    if override:
        if override.lower() in ("word-com", "word_com", "winword"):
            return _word_com_available()
        if override.lower() in ("none", "off", "disabled"):
            return None
        if Path(override).is_file():
            return LibreOfficeConverter(override)
        found = shutil.which(override)
        if found:
            return LibreOfficeConverter(found)
        return None
    for name in ("soffice", "libreoffice", "lowriter"):
        found = shutil.which(name)
        if found:
            return LibreOfficeConverter(found)
    return _word_com_available()
