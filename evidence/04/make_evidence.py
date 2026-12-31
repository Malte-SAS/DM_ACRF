"""Room 04 可重跑证据脚本（04-A / 04-B / 04-C）。

运行：.venv/Scripts/python.exe -B evidence/04/make_evidence.py
所有输入为 evidence/04/samples 的合成资料，原件只读；输出另存 evidence/04/results。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "clinical-crf-to-cdisc"))

from crf.import_word import (  # noqa: E402
    CONVERTER_ENV,
    ConverterInfo,
    ERROR_CONVERTER_TIMEOUT,
    ERROR_CORRUPT_FILE,
    ERROR_MISSING_CONVERTER,
    STATUS_FAILED,
    STATUS_OK,
    ScriptedConverter,
    compare_reports,
    detect_format,
    discover_converter,
    import_word,
    sha256_bytes,
    write_manifest,
)

SAMPLES = ROOT / "evidence" / "04" / "samples"
RESULTS = ROOT / "evidence" / "04" / "results"
TEMP_ROOT = ROOT / ".tmp" / "word_evidence"
STUDY = "ROOM04-SYN-001"


def dump(name: str, obj) -> Path:
    path = RESULTS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def read_sample(name: str) -> tuple[bytes, str]:
    path = SAMPLES / name
    return path.read_bytes(), sha256_bytes(path.read_bytes())


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    before_hashes = {
        p.name: sha256_bytes(p.read_bytes())
        for p in sorted(SAMPLES.iterdir())
        if p.is_file()
    }
    converter = discover_converter()
    converter_info = converter.info.to_dict() if converter else None
    commands = [
        "python -B evidence/04/make_samples.py",
        "python -B evidence/04/make_evidence.py",
        "python -B -m pytest -q --basetemp=.tmp/pytest",
    ]

    # ---------- 04-A：按内容识别、原件摘要、隔离转换 ----------
    a_rows = []
    for name in (
        "sample_crf.docx",
        "sample_crf.doc",
        "sample_crf_swapped.doc",
        "sample_crf_swapped.docx",
        "corrupt.docx",
        "corrupt.doc",
        "truncated_magic.doc",
        "truncated_partial.doc",
        "nonword_ole.doc",
    ):
        data, digest = read_sample(name)
        info = detect_format(data, name)
        report = import_word(data, name, STUDY, temp_root=TEMP_ROOT)
        write_manifest(report, RESULTS / "04-A" / f"{name}.manifest.json")
        a_rows.append(
            {
                "filename": name,
                "detected": info.detected,
                "extension": info.extension,
                "extension_matches": info.extension_matches,
                "original_sha256_before": digest,
                "original_sha256_after": sha256_bytes(SAMPLES.joinpath(name).read_bytes()),
                "status": report.status,
                "error_category": report.error_category,
                "converter": report.conversion.converter.to_dict() if report.conversion else None,
                "temp_cleanup": report.temp_cleanup,
            }
        )
    dump("04-A/detection.json", {"converter": converter_info, "cases": a_rows})

    # ---------- 04-B：真实转换与模拟结果分列 ----------
    docx_bytes, _ = read_sample("sample_crf.docx")
    doc_bytes, _ = read_sample("sample_crf.doc")
    real_docx = import_word(docx_bytes, "sample_crf.docx", STUDY, temp_root=TEMP_ROOT)
    real_doc = import_word(doc_bytes, "sample_crf.doc", STUDY, temp_root=TEMP_ROOT)
    write_manifest(real_docx, RESULTS / "04-B" / "real-docx.manifest.json")
    write_manifest(real_doc, RESULTS / "04-B" / "real-doc.manifest.json")
    real_diff = compare_reports(real_docx, real_doc)
    dump("04-B/real-diff.json", real_diff)
    dump(
        "04-B/real-grid.json",
        {
            "headers": real_diff["headers"],
            "visits": real_diff["visits"],
            "units": real_diff["units"],
            "options": real_diff["options"],
            "merge_range_count": real_diff["merge_range_count"],
            "merge_range_diff": real_diff["merge_range_diff"],
            "field_set_diff": real_diff["field_set_diff"],
            "dp_id_diff": real_diff["dp_id_diff"],
            "content_diff": real_diff["content_diff"],
            "source_columns_changed": real_diff["source_columns_changed"],
            "source_trace_docx": real_docx.source_trace,
            "source_trace_doc": real_doc.source_trace,
        },
    )

    # 模拟转换：注入 ScriptedConverter 产出与 DOCX 同内容字节，不调用真实转换器
    simulated = ScriptedConverter(
        "ok",
        payload_bytes=docx_bytes,
        info=ConverterInfo("scripted", "simulated", "1.0", "scripted:ok"),
    )
    sim_doc = import_word(doc_bytes, "sample_crf.doc", STUDY, converter=simulated, temp_root=TEMP_ROOT)
    write_manifest(sim_doc, RESULTS / "04-B" / "simulated-doc.manifest.json")
    sim_diff = compare_reports(real_docx, sim_doc)
    dump("04-B/simulated-diff.json", sim_diff)
    dump(
        "04-B/split-real-vs-simulated.json",
        {
            "real_conversion": real_doc.manifest()["conversion"],
            "simulated_conversion": sim_doc.manifest()["conversion"],
            "real_field_set_diff": real_diff["field_set_diff"],
            "simulated_field_set_diff": sim_diff["field_set_diff"],
            "real_content_diff": real_diff["content_diff"],
            "simulated_content_diff": sim_diff["content_diff"],
        },
    )

    # ---------- 04-C：损坏、缺转换器、模拟超时、正常重试 ----------
    corrupt_docx_bytes, _ = read_sample("corrupt.docx")
    corrupt_doc_bytes, _ = read_sample("corrupt.doc")
    c_cases = {
        "corrupt-docx": import_word(corrupt_docx_bytes, "corrupt.docx", STUDY, temp_root=TEMP_ROOT),
        "corrupt-doc": import_word(corrupt_doc_bytes, "corrupt.doc", STUDY, temp_root=TEMP_ROOT),
        "missing-converter": import_word(
            doc_bytes, "sample_crf.doc", STUDY, converter=ScriptedConverter("missing"), temp_root=TEMP_ROOT
        ),
        "converter-timeout": import_word(
            doc_bytes, "sample_crf.doc", STUDY, converter=ScriptedConverter("timeout"), temp_root=TEMP_ROOT
        ),
        "conversion-corrupt-output": import_word(
            doc_bytes, "sample_crf.doc", STUDY, converter=ScriptedConverter("corrupt"), temp_root=TEMP_ROOT
        ),
    }
    c_rows = []
    for case_id, report in c_cases.items():
        write_manifest(report, RESULTS / "04-C" / f"{case_id}.manifest.json")
        c_rows.append(
            {
                "case": case_id,
                "status": report.status,
                "error_category": report.error_category,
                "error_message": report.error_message,
                "registry_is_none": report.registry is None,
                "manifest_points": report.manifest()["points"],
                "manifest_occurrences": report.manifest()["occurrences"],
                "temp_cleanup": report.temp_cleanup,
            }
        )
    # 环境变量显式禁用转换器
    old_env = os.environ.get(CONVERTER_ENV)
    os.environ[CONVERTER_ENV] = "none"
    try:
        env_report = import_word(doc_bytes, "sample_crf.doc", STUDY, temp_root=TEMP_ROOT)
    finally:
        if old_env is None:
            os.environ.pop(CONVERTER_ENV, None)
        else:
            os.environ[CONVERTER_ENV] = old_env
    write_manifest(env_report, RESULTS / "04-C" / "env-disabled-converter.manifest.json")
    c_rows.append(
        {
            "case": "env-disabled-converter",
            "status": env_report.status,
            "error_category": env_report.error_category,
            "error_message": env_report.error_message,
            "registry_is_none": env_report.registry is None,
            "manifest_points": env_report.manifest()["points"],
            "manifest_occurrences": env_report.manifest()["occurrences"],
            "temp_cleanup": env_report.temp_cleanup,
        }
    )
    # 失败后正常重试
    retry = import_word(doc_bytes, "sample_crf.doc", STUDY, temp_root=TEMP_ROOT)
    write_manifest(retry, RESULTS / "04-C" / "retry-ok.manifest.json")
    dump(
        "04-C/summary.json",
        {
            "cases": c_rows,
            "retry": {
                "status": retry.status,
                "error_category": retry.error_category,
                "points": retry.manifest()["points"],
                "occurrences": retry.manifest()["occurrences"],
                "temp_cleanup": retry.temp_cleanup,
            },
            "temp_root_remaining": [p.name for p in TEMP_ROOT.iterdir()],
        },
    )

    # ---------- R04-01：截断/非 Word OLE 在调用转换器前判 CORRUPT ----------
    trap = ScriptedConverter(
        "ok",
        payload_bytes=docx_bytes,
        info=ConverterInfo("trap", "simulated", "1.0", "scripted:trap"),
    )
    malformed_inputs = [
        ("truncated-magic-8bytes", (SAMPLES / "truncated_magic.doc").read_bytes(), "truncated_magic.doc"),
        ("truncated-partial-2048bytes", (SAMPLES / "truncated_partial.doc").read_bytes(), "truncated_partial.doc"),
        ("nonword-ole", (SAMPLES / "nonword_ole.doc").read_bytes(), "nonword_ole.doc"),
        ("legacy-corrupt-ole", (SAMPLES / "corrupt.doc").read_bytes(), "corrupt.doc"),
        ("broken-bytes", b"broken", "broken.doc"),
    ]
    r01_cases = []
    for case_id, data, filename in malformed_inputs:
        before_hash = sha256_bytes(data)
        calls_before = len(trap.calls)
        with_trap = import_word(data, filename, STUDY, converter=trap, temp_root=TEMP_ROOT)
        trap_calls = len(trap.calls) - calls_before
        with patch("crf.import_word.importer.discover_converter", return_value=None):
            disabled = import_word(data, filename, STUDY)
        info = detect_format(data, filename)
        r01_cases.append(
            {
                "case": case_id,
                "filename": filename,
                "size": len(data),
                "detected": info.detected,
                "reason": info.reason,
                "original_sha256_before": before_hash,
                "original_sha256_after": sha256_bytes(data),
                "with_trap_converter": {
                    "status": with_trap.status,
                    "error_category": with_trap.error_category,
                    "registry_is_none": with_trap.registry is None,
                    "manifest_points": with_trap.manifest()["points"],
                    "manifest_occurrences": with_trap.manifest()["occurrences"],
                    "converter_calls": trap_calls,
                },
                "converter_disabled": {
                    "status": disabled.status,
                    "error_category": disabled.error_category,
                    "converter_unavailable": disabled.converter_unavailable,
                    "registry_is_none": disabled.registry is None,
                },
            }
        )
        write_manifest(with_trap, RESULTS / "R04-01" / f"{case_id}.with-trap.manifest.json")
        write_manifest(disabled, RESULTS / "R04-01" / f"{case_id}.converter-disabled.manifest.json")

    calls_before = len(trap.calls)
    valid_doc_trap = import_word(doc_bytes, "sample_crf.doc", STUDY, converter=trap, temp_root=TEMP_ROOT)
    valid_doc_trap_calls = len(trap.calls) - calls_before
    with patch("crf.import_word.importer.discover_converter", return_value=None):
        valid_doc_missing = import_word(doc_bytes, "sample_crf.doc", STUDY)
    valid_docx = import_word(docx_bytes, "sample_crf.docx", STUDY)
    r01_control = {
        "valid_doc_with_trap_converter": {
            "status": valid_doc_trap.status,
            "error_category": valid_doc_trap.error_category,
            "detected": valid_doc_trap.detection.detected,
            "converter_calls": valid_doc_trap_calls,
            "points": valid_doc_trap.manifest()["points"],
        },
        "valid_doc_converter_disabled": {
            "status": valid_doc_missing.status,
            "error_category": valid_doc_missing.error_category,
            "detected": valid_doc_missing.detection.detected,
            "converter_unavailable": valid_doc_missing.converter_unavailable,
            "registry_is_none": valid_doc_missing.registry is None,
        },
        "valid_docx_direct": {
            "status": valid_docx.status,
            "error_category": valid_docx.error_category,
            "detected": valid_docx.detection.detected,
            "points": valid_docx.manifest()["points"],
        },
    }
    dump("R04-01/summary.json", {"cases": r01_cases, "controls": r01_control})
    r01_ok = all(
        c["detected"] == "CORRUPT"
        and c["original_sha256_before"] == c["original_sha256_after"]
        and c["with_trap_converter"]["status"] == STATUS_FAILED
        and c["with_trap_converter"]["error_category"] == ERROR_CORRUPT_FILE
        and c["with_trap_converter"]["registry_is_none"]
        and c["with_trap_converter"]["manifest_points"] == 0
        and c["with_trap_converter"]["manifest_occurrences"] == 0
        and c["with_trap_converter"]["converter_calls"] == 0
        and c["converter_disabled"]["status"] == STATUS_FAILED
        and c["converter_disabled"]["error_category"] == ERROR_CORRUPT_FILE
        and c["converter_disabled"]["registry_is_none"]
        and c["converter_disabled"]["converter_unavailable"] is False
        for c in r01_cases
    )

    after_hashes = {
        p.name: sha256_bytes(p.read_bytes())
        for p in sorted(SAMPLES.iterdir())
        if p.is_file()
    }
    dump(
        "evidence_summary.json",
        {
            "study": STUDY,
            "converter": converter_info,
            "04-A": {
                "all_original_hashes_unchanged": before_hashes == after_hashes,
                "before": before_hashes,
                "after": after_hashes,
                "count": len(a_rows),
            },
            "04-B": {
                "real_status": [real_docx.status, real_doc.status],
                "field_set_diff": real_diff["field_set_diff"],
                "content_diff": real_diff["content_diff"],
                "merge_range_diff": real_diff["merge_range_diff"],
                "source_columns_changed": real_diff["source_columns_changed"],
                "simulated_status": sim_doc.status,
                "simulated_field_set_diff": sim_diff["field_set_diff"],
            },
            "04-C": {
                "error_categories": sorted({r["error_category"] for r in c_rows}),
                "all_failures_have_no_success_record": all(
                    r["status"] == STATUS_FAILED
                    and r["registry_is_none"]
                    and r["manifest_points"] == 0
                    and r["temp_cleanup"]["cleaned"]
                    for r in c_rows
                ),
                "retry_status": retry.status,
                "temp_root_remaining": [p.name for p in TEMP_ROOT.iterdir()],
            },
            "R04-01": {
                "malformed_cases": len(r01_cases),
                "all_malformed_corrupt_no_converter_call_no_success_record": r01_ok,
                "error_categories": sorted(
                    {c["with_trap_converter"]["error_category"] for c in r01_cases}
                    | {c["converter_disabled"]["error_category"] for c in r01_cases}
                ),
                "valid_doc_with_trap_converter": valid_doc_trap.status,
                "valid_doc_converter_disabled": valid_doc_missing.error_category,
                "valid_docx_direct": valid_docx.status,
            },
            "commands": commands,
        },
    )
    (RESULTS / "commands.txt").write_text("\n".join(commands) + "\n", encoding="utf-8")
    print(json.dumps(json.loads((RESULTS / "evidence_summary.json").read_text(encoding="utf-8")),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
