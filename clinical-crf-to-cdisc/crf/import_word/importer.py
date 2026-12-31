"""DOC / DOCX 只读导入主入口，输出逐次导入清单。

不修改 crf.parser / crf.models / crf.storage 与 schema.sql；
DOC 转换成功后复用同一 DOCX 解析函数，并把 Registry.sha256 锚定回原件摘要。
"""

from __future__ import annotations

import json
import shutil
import tempfile
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from ..parser import parse
from .converter import (
    Converter,
    ConverterTimeoutError,
    ConversionOutput,
    MissingConverterError,
    discover_converter,
)
from .detect import FORMAT_CORRUPT, FORMAT_DOC, FORMAT_DOCX, FormatInfo, detect_format

MANIFEST_SCHEMA = "dm-acrf/import-word/manifest/1.0"
STATUS_OK = "OK"
STATUS_FAILED = "FAILED"

ERROR_CORRUPT_FILE = "CORRUPT_FILE"
ERROR_MISSING_CONVERTER = "MISSING_CONVERTER"
ERROR_CONVERTER_TIMEOUT = "CONVERTER_TIMEOUT"

SOURCE_COLUMNS = (
    "LOCATION",
    "SOURCE_TABLE",
    "SOURCE_PAGE",
    "SOURCE_PROMPT",
    "SOURCE_FILE",
    "original_sha256",
)
CONTENT_COLUMNS = (
    "FORM",
    "SECTION",
    "VISIT",
    "SOURCE_FIELD",
    "RESPONSE_TYPE",
    "UNIT",
    "RESPONSE_OPTIONS",
)


@dataclass
class ImportReport:
    status: str
    error_category: str
    error_message: str
    filename: str
    study: str
    detection: FormatInfo
    conversion: ConversionOutput | None = None
    converter_unavailable: bool = False
    temp_cleanup: dict = field(default_factory=dict)
    registry: object | None = None
    source_trace: list[dict] = field(default_factory=list)

    @property
    def original_sha256(self) -> str:
        return self.detection.sha256

    def manifest(self) -> dict:
        registry = self.registry
        points = sorted({p.FIELD for p in registry.points.values()}) if registry else []
        visits = sorted({o.VISIT for o in registry.occurrences if o.VISIT}) if registry else []
        units = sorted({p.UNIT for p in registry.points.values() if p.UNIT}) if registry else []
        options = sorted({opt for p in registry.points.values() for opt in p.RESPONSE_OPTIONS}) if registry else []
        return {
            "schema": MANIFEST_SCHEMA,
            "status": self.status,
            "error_category": self.error_category,
            "error_message": self.error_message,
            "filename": self.filename,
            "study": self.study,
            "detected_format": self.detection.detected,
            "extension": self.detection.extension,
            "extension_matches": self.detection.extension_matches,
            "original_sha256": self.original_sha256,
            "original_size": self.detection.size,
            "parsed_sha256": self.conversion.converted_sha256 if self.conversion else self.original_sha256,
            "conversion": self.conversion.to_dict() if self.conversion else None,
            "converter_unavailable": self.converter_unavailable,
            "temp_cleanup": self.temp_cleanup,
            "points": len(registry.points) if registry else 0,
            "occurrences": len(registry.occurrences) if registry else 0,
            "field_set": points,
            "visits": visits,
            "units": units,
            "options": options,
            "issues": registry.issues if registry else [],
            "source_trace": self.source_trace,
        }


def _cleanup(workdir: Path | None) -> dict:
    if workdir is None:
        return {"workdir": None, "created": False, "cleaned": True, "remaining": []}
    shutil.rmtree(workdir, ignore_errors=True)
    remaining = [p.name for p in workdir.iterdir()] if workdir.exists() else []
    if not workdir.exists():
        return {"workdir": str(workdir), "created": True, "cleaned": True, "remaining": []}
    return {"workdir": str(workdir), "created": True, "cleaned": False, "remaining": remaining}


def _source_trace(registry, original_sha256: str, parsed_sha256: str) -> list[dict]:
    trace = []
    for o in registry.occurrences:
        p = registry.points[o.DP_ID]
        trace.append(
            {
                "DP_ID": o.DP_ID,
                "FIELD": p.FIELD,
                "FORM": o.FORM,
                "SECTION": o.SECTION,
                "VISIT": o.VISIT,
                "SOURCE_FIELD": o.SOURCE_FIELD,
                "UNIT": p.UNIT,
                "RESPONSE_OPTIONS": list(p.RESPONSE_OPTIONS),
                "SOURCE_FILE": o.SOURCE_FILE,
                "SOURCE_TABLE": o.SOURCE_TABLE,
                "SOURCE_PAGE": o.SOURCE_PAGE,
                "SOURCE_PROMPT": o.SOURCE_PROMPT,
                "LOCATION": o.LOCATION,
                "original_sha256": original_sha256,
                "parsed_sha256": parsed_sha256,
            }
        )
    return trace


def import_word(
    data: bytes,
    filename: str,
    study: str,
    *,
    converter: Converter | None = None,
    temp_root: str | Path | None = None,
    timeout: float = 60.0,
) -> ImportReport:
    """只读导入单份 DOC 或 DOCX，返回报告（失败时 registry 为 None，无成功记录）。

    converter 可显式注入；未注入时按本机可用转换器自动发现。
    temp_root 可指定独立临时目录根；DOC 转换只在该根下新建的独占目录中进行。
    """
    detection = detect_format(data, filename)
    original = detection.sha256
    if detection.detected == FORMAT_CORRUPT:
        return ImportReport(
            status=STATUS_FAILED,
            error_category=ERROR_CORRUPT_FILE,
            error_message=f"unrecognized or damaged file: {detection.reason}",
            filename=filename,
            study=study,
            detection=detection,
            temp_cleanup=_cleanup(None),
        )

    workdir: Path | None = None
    try:
        if detection.detected == FORMAT_DOCX:
            registry = parse(data, filename, study)
            registry.sha256 = original
            parsed_sha256 = original
            conversion = None
        else:
            active = converter if converter is not None else discover_converter()
            if active is None:
                return ImportReport(
                    status=STATUS_FAILED,
                    error_category=ERROR_MISSING_CONVERTER,
                    error_message="no local DOC-to-DOCX converter available",
                    filename=filename,
                    study=study,
                    detection=detection,
                    converter_unavailable=True,
                    temp_cleanup=_cleanup(None),
                )
            if temp_root is not None:
                Path(temp_root).mkdir(parents=True, exist_ok=True)
            workdir = Path(
                tempfile.mkdtemp(prefix="dm_acrf_word_", dir=str(temp_root) if temp_root else None)
            ).resolve()
            conversion = active.convert(data, workdir, timeout)
            if detect_format(conversion.docx_bytes, conversion.converted_filename).detected != FORMAT_DOCX:
                raise ValueError("converter output is not a valid DOCX package")
            registry = parse(conversion.docx_bytes, filename, study)
            registry.sha256 = original
            parsed_sha256 = conversion.converted_sha256
        return ImportReport(
            status=STATUS_OK,
            error_category="",
            error_message="",
            filename=filename,
            study=study,
            detection=detection,
            conversion=conversion,
            temp_cleanup=_cleanup(workdir),
            registry=registry,
            source_trace=_source_trace(registry, original, parsed_sha256),
        )
    except ConverterTimeoutError as exc:
        return ImportReport(
            status=STATUS_FAILED,
            error_category=ERROR_CONVERTER_TIMEOUT,
            error_message=str(exc),
            filename=filename,
            study=study,
            detection=detection,
            temp_cleanup=_cleanup(workdir),
        )
    except MissingConverterError as exc:
        return ImportReport(
            status=STATUS_FAILED,
            error_category=ERROR_MISSING_CONVERTER,
            error_message=str(exc),
            filename=filename,
            study=study,
            detection=detection,
            converter_unavailable=True,
            temp_cleanup=_cleanup(workdir),
        )
    except Exception as exc:
        return ImportReport(
            status=STATUS_FAILED,
            error_category=ERROR_CORRUPT_FILE,
            error_message=f"{type(exc).__name__}: {exc}",
            filename=filename,
            study=study,
            detection=detection,
            temp_cleanup=_cleanup(workdir),
        )


def write_manifest(report: ImportReport, path: str | Path) -> Path:
    """将导入清单另存到独立文件；不触碰原件，失败也写失败清单。"""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report.manifest(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return dest


def _merge_blocks(registry) -> list[dict]:
    return [
        {"location": b.get("location"), "table": b.get("table"), "merge": b.get("merge")}
        for b in (registry.blocks if registry else [])
        if b.get("merge")
    ]


def compare_reports(left: ImportReport, right: ImportReport) -> dict:
    """逐格比对两份报告的字段集合、合并范围、表头、访视、字段、单位、选项与来源列。"""
    lreg, rreg = left.registry, right.registry
    lfields = sorted({p.FIELD for p in lreg.points.values()}) if lreg else []
    rfields = sorted({p.FIELD for p in rreg.points.values()}) if rreg else []
    ldp = sorted(lreg.points.keys()) if lreg else []
    rdp = sorted(rreg.points.keys()) if rreg else []
    lrows = lreg.rows() if lreg else []
    rrows = rreg.rows() if rreg else []

    content_diff = []
    source_diff = []
    for idx, (lr, rr) in enumerate(zip(lrows, rrows)):
        for col in CONTENT_COLUMNS:
            if lr.get(col) != rr.get(col):
                content_diff.append({"index": idx, "column": col, "left": lr.get(col), "right": rr.get(col)})
        for col in SOURCE_COLUMNS:
            lv = lr.get(col) if col in lr else left.original_sha256
            rv = rr.get(col) if col in rr else right.original_sha256
            if lv != rv:
                source_diff.append({"index": idx, "column": col, "left": lv, "right": rv})

    lm, rm = _merge_blocks(lreg), _merge_blocks(rreg)
    merge_diff = []
    for idx, (lb, rb) in enumerate(zip(lm, rm)):
        if lb != rb:
            merge_diff.append({"index": idx, "left": lb, "right": rb})

    return {
        "left": {"filename": left.filename, "original_sha256": left.original_sha256,
                 "detected_format": left.detection.detected},
        "right": {"filename": right.filename, "original_sha256": right.original_sha256,
                  "detected_format": right.detection.detected},
        "field_set_diff": {
            "left_only": sorted(set(lfields) - set(rfields)),
            "right_only": sorted(set(rfields) - set(lfields)),
        },
        "dp_id_diff": {
            "left_only": sorted(set(ldp) - set(rdp)),
            "right_only": sorted(set(rdp) - set(ldp)),
        },
        "occurrence_count": {"left": len(lreg.occurrences) if lreg else 0,
                             "right": len(rreg.occurrences) if rreg else 0},
        "content_diff": content_diff,
        "merge_range_diff": merge_diff,
        "merge_range_count": {"left": len(lm), "right": len(rm)},
        "source_column_diff": source_diff,
        "source_columns_changed": sorted({d["column"] for d in source_diff}),
        "headers": {"left": sorted({r["FORM"] for r in lrows} | {r["SECTION"] for r in lrows}),
                    "right": sorted({r["FORM"] for r in rrows} | {r["SECTION"] for r in rrows})},
        "visits": {"left": left.manifest()["visits"], "right": right.manifest()["visits"]},
        "units": {"left": left.manifest()["units"], "right": right.manifest()["units"]},
        "options": {"left": left.manifest()["options"], "right": right.manifest()["options"]},
    }
