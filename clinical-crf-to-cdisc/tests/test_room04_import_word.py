"""Room 04 · DOC 与 DOCX 只读导入：正例、反例与回归测试。"""
from __future__ import annotations

import json
import os
import struct
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from docx import Document

from crf.import_word import (
    CONVERTER_ENV,
    ERROR_CONVERTER_TIMEOUT,
    ERROR_CORRUPT_FILE,
    ERROR_MISSING_CONVERTER,
    FORMAT_CORRUPT,
    FORMAT_DOC,
    FORMAT_DOCX,
    STATUS_FAILED,
    STATUS_OK,
    ConverterInfo,
    ScriptedConverter,
    compare_reports,
    detect_format,
    discover_converter,
    import_word,
    sha256_bytes,
    write_manifest,
)

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "evidence" / "04" / "samples"
STUDY = "ROOM04-SYN-TEST"


def _synthetic_docx() -> bytes:
    """合成合并表头、访视、体重（kg）、是否用药（是/否）。"""
    doc = Document()
    doc.add_paragraph("表单：体格检查", style="Heading 1")
    doc.add_paragraph("筛选期")
    table = doc.add_table(rows=4, cols=4)
    table.style = "Table Grid"
    table.rows[0].cells[1].merge(table.rows[0].cells[3]).text = "访视评估"
    for col, text in enumerate(("检查项目", "筛选期", "基线期", "治疗结束")):
        table.rows[1].cells[col].text = text
    table.rows[2].cells[0].text = "体重（kg）"
    table.rows[3].cells[0].text = "是否用药 ○是 ○否"
    for col in range(1, 4):
        table.rows[2].cells[col].text = "___"
        table.rows[3].cells[col].text = ""
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _ole_document(streams: dict[str, bytes]) -> bytes:
    """构造结构合法的极简 OLE2/CFB 文件（单 FAT + 单目录扇区，流均 >= 4096 字节走常规 FAT）。"""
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

    entries = [entry("Root Entry", 5, 0xFFFFFFFE, 0, right=0xFFFFFFFF)]
    entries[0] = bytearray(entries[0])
    struct.pack_into("<I", entries[0], 76, 1 if padded else 0xFFFFFFFF)
    entries[0] = bytes(entries[0])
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


def _fib(n_fib: int = 0x00C1, flags: int = 0x0200, w_ident: int = 0xA5EC) -> bytes:
    """Word 二进制 FIB 起始 32 字节（FibBase：wIdent, nFib, unused, lid, pnNext, flags）。"""
    return struct.pack("<6H", w_ident, n_fib, 0, 0x0409, 0, flags) + b"\x00" * 20


def _synthetic_doc() -> bytes:
    return _ole_document({"WordDocument": _fib() + b"\x00" * 64, "1Table": b"\x00" * 64})


def _nonword_ole() -> bytes:
    return _ole_document({"Workbook": b"\x00" * 64})


@pytest.fixture
def docx_bytes():
    return _synthetic_docx()


@pytest.fixture
def doc_bytes():
    return _synthetic_doc()


@pytest.fixture
def converter(docx_bytes):
    return ScriptedConverter(
        "ok",
        payload_bytes=docx_bytes,
        info=ConverterInfo("scripted", "simulated", "1.0", "scripted:ok"),
    )


def test_detect_format_by_content_not_extension(docx_bytes, doc_bytes):
    assert detect_format(docx_bytes, "a.docx").detected == FORMAT_DOCX
    assert detect_format(docx_bytes, "a.doc").detected == FORMAT_DOCX
    assert detect_format(docx_bytes, "a.doc").extension_matches is False
    assert detect_format(doc_bytes, "a.doc").detected == FORMAT_DOC
    assert detect_format(doc_bytes, "a.docx").detected == FORMAT_DOC
    assert detect_format(doc_bytes, "a.docx").extension_matches is False


@pytest.mark.parametrize(
    "data,name",
    [
        (b"", "empty.docx"),
        (b"random bytes", "random.doc"),
        (b"PK\x03\x04" + b"\x00" * 24 + b"missing-parts", "corrupt.docx"),
        (bytes(range(256)), "corrupt.bin"),
    ],
)
def test_detect_corrupt(data, name):
    info = detect_format(data, name)
    assert info.detected == FORMAT_CORRUPT
    assert info.sha256 == sha256_bytes(data)
    report = import_word(data, name, STUDY)
    assert report.status == STATUS_FAILED
    assert report.error_category == ERROR_CORRUPT_FILE
    assert report.registry is None


def test_docx_direct_parse_keeps_original_digest(docx_bytes):
    report = import_word(docx_bytes, "sample.docx", STUDY)
    assert report.status == STATUS_OK
    assert report.error_category == ""
    assert report.original_sha256 == sha256_bytes(docx_bytes)
    assert report.manifest()["parsed_sha256"] == report.original_sha256
    assert report.conversion is None
    assert report.temp_cleanup["created"] is False
    fields = set(report.manifest()["field_set"])
    assert {"体重", "是否用药"}.issubset(fields)
    assert "kg" in report.manifest()["units"]
    assert set(report.manifest()["options"]) == {"是", "否"}


def test_doc_isolated_conversion_reuses_docx_parser(doc_bytes, docx_bytes, converter, tmp_path):
    before = sha256_bytes(doc_bytes)
    report = import_word(doc_bytes, "sample.doc", STUDY, converter=converter, temp_root=tmp_path)
    assert report.status == STATUS_OK
    assert report.original_sha256 == before
    assert report.registry.sha256 == before
    assert report.conversion is not None
    assert report.conversion.converted_sha256 == sha256_bytes(docx_bytes)
    assert report.conversion.converted_sha256 != before
    assert report.temp_cleanup["cleaned"] is True
    assert list(tmp_path.iterdir()) == []
    assert len(converter.calls) == 1
    assert converter.calls[0]["input_sha256"] == before
    workdir = Path(converter.calls[0]["workdir"])
    assert workdir.parent == tmp_path.resolve()
    assert not workdir.exists()


def test_compare_reports_field_set_equal_and_source_only_diff(docx_bytes, doc_bytes, converter, tmp_path):
    left = import_word(docx_bytes, "sample.docx", STUDY)
    right = import_word(doc_bytes, "sample.doc", STUDY, converter=converter, temp_root=tmp_path)
    assert left.status == STATUS_OK and right.status == STATUS_OK
    diff = compare_reports(left, right)
    assert diff["field_set_diff"] == {"left_only": [], "right_only": []}
    assert diff["dp_id_diff"] == {"left_only": [], "right_only": []}
    assert diff["content_diff"] == []
    assert diff["merge_range_diff"] == []
    assert diff["source_columns_changed"] == ["SOURCE_FILE", "original_sha256"]
    assert diff["visits"] == {"left": ["筛选期"], "right": ["筛选期"]}
    assert diff["units"] == {"left": ["kg"], "right": ["kg"]}
    assert diff["options"] == {"left": ["否", "是"], "right": ["否", "是"]}
    assert left.source_trace[0]["SOURCE_TABLE"] == right.source_trace[0]["SOURCE_TABLE"] == "T1"


def test_converter_timeout_has_no_success_record(doc_bytes, tmp_path):
    sim = ScriptedConverter("timeout")
    report = import_word(doc_bytes, "sample.doc", STUDY, converter=sim, temp_root=tmp_path)
    assert report.status == STATUS_FAILED
    assert report.error_category == ERROR_CONVERTER_TIMEOUT
    assert report.registry is None
    assert report.manifest()["points"] == 0
    assert report.manifest()["occurrences"] == 0
    assert report.temp_cleanup["cleaned"] is True
    assert list(tmp_path.iterdir()) == []


def test_missing_converter_explicit_and_env_disabled(doc_bytes, tmp_path, monkeypatch):
    report = import_word(
        doc_bytes, "sample.doc", STUDY, converter=ScriptedConverter("missing"), temp_root=tmp_path
    )
    assert report.status == STATUS_FAILED
    assert report.error_category == ERROR_MISSING_CONVERTER
    assert report.registry is None
    monkeypatch.setenv(CONVERTER_ENV, "none")
    assert discover_converter() is None
    env_report = import_word(doc_bytes, "sample.doc", STUDY, temp_root=tmp_path)
    assert env_report.status == STATUS_FAILED
    assert env_report.error_category == ERROR_MISSING_CONVERTER
    assert env_report.converter_unavailable is True


def test_corrupt_conversion_output_classified_as_corrupt(doc_bytes, tmp_path):
    sim = ScriptedConverter("corrupt", payload_bytes=b"not-a-docx")
    report = import_word(doc_bytes, "sample.doc", STUDY, converter=sim, temp_root=tmp_path)
    assert report.status == STATUS_FAILED
    assert report.error_category == ERROR_CORRUPT_FILE
    assert report.registry is None
    assert report.temp_cleanup["cleaned"] is True


def test_failure_then_retry_normal_file(doc_bytes, docx_bytes, converter, tmp_path):
    failed = import_word(doc_bytes, "sample.doc", STUDY, converter=ScriptedConverter("timeout"), temp_root=tmp_path)
    assert failed.status == STATUS_FAILED
    write_manifest(failed, tmp_path / "failed.json")
    retry = import_word(doc_bytes, "sample.doc", STUDY, converter=converter, temp_root=tmp_path)
    assert retry.status == STATUS_OK
    write_manifest(retry, tmp_path / "retry.json")
    failure_manifest = json.loads((tmp_path / "failed.json").read_text(encoding="utf-8"))
    retry_manifest = json.loads((tmp_path / "retry.json").read_text(encoding="utf-8"))
    assert failure_manifest["points"] == 0 and failure_manifest["source_trace"] == []
    assert retry_manifest["points"] > 0 and len(retry_manifest["source_trace"]) == retry_manifest["occurrences"]
    assert retry_manifest["original_sha256"] == sha256_bytes(doc_bytes)
    assert list(tmp_path.glob("dm_acrf_word_*")) == []


def test_swapped_extensions_are_imported_by_content(docx_bytes, doc_bytes, converter, tmp_path):
    swapped_docx_named = import_word(docx_bytes, "swapped.doc", STUDY)
    swapped_doc_named = import_word(doc_bytes, "swapped.docx", STUDY, converter=converter, temp_root=tmp_path)
    assert swapped_docx_named.status == STATUS_OK
    assert swapped_docx_named.detection.detected == FORMAT_DOCX
    assert swapped_docx_named.detection.extension_matches is False
    assert swapped_docx_named.conversion is None
    assert swapped_docx_named.registry.filename == "swapped.doc"
    assert swapped_docx_named.registry.sha256 == sha256_bytes(docx_bytes)
    assert swapped_docx_named.registry.sha256 == swapped_docx_named.original_sha256
    assert swapped_doc_named.status == STATUS_OK
    assert swapped_doc_named.detection.detected == FORMAT_DOC
    assert swapped_doc_named.detection.extension_matches is False
    assert swapped_doc_named.conversion is not None
    assert swapped_doc_named.registry.sha256 == sha256_bytes(doc_bytes)


@pytest.mark.skipif(os.name != "nt", reason="Word COM requires Windows")
def test_real_word_com_conversion_with_synthetic_pair():
    if not (SAMPLES / "sample_crf.doc").is_file() or not (SAMPLES / "sample_crf.docx").is_file():
        pytest.skip("evidence/04/samples synthetic pair not generated")
    word_exe = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft Office/root/Office16/WINWORD.EXE"
    if not word_exe.is_file():
        pytest.skip("local Word COM converter unavailable")
    docx_data = (SAMPLES / "sample_crf.docx").read_bytes()
    doc_data = (SAMPLES / "sample_crf.doc").read_bytes()
    tmp = ROOT / ".tmp" / "word_test"
    left = import_word(docx_data, "sample_crf.docx", STUDY, temp_root=tmp)
    right = import_word(doc_data, "sample_crf.doc", STUDY, temp_root=tmp)
    assert left.status == STATUS_OK
    assert right.status == STATUS_OK
    assert right.conversion.converter.kind == "word_com"
    assert right.registry.sha256 == sha256_bytes(doc_data)
    assert right.temp_cleanup["cleaned"] is True
    diff = compare_reports(left, right)
    assert diff["field_set_diff"] == {"left_only": [], "right_only": []}
    assert diff["content_diff"] == []
    assert diff["merge_range_diff"] == []


# ---------- R04-01：OLE2 容器与 Word 结构校验（调用转换器之前） ----------

def test_r04_01_ole_header_only_and_nonword_ole_are_corrupt():
    for data in (_OLE_MAGIC, _OLE_MAGIC + b"\x00" * 120, _nonword_ole()):
        info = detect_format(data, "sample.doc")
        assert info.detected == FORMAT_CORRUPT
        assert info.sha256 == sha256_bytes(data)
    truncated = detect_format(_OLE_MAGIC, "sample.doc")
    assert "truncated OLE2 header" in truncated.reason
    nonword = detect_format(_nonword_ole(), "sample.doc")
    assert "no WordDocument stream" in nonword.reason


@pytest.mark.parametrize(
    "truncated",
    [
        _OLE_MAGIC,
        _OLE_MAGIC + b"\x00" * 120,
        _synthetic_doc()[:512],
        _synthetic_doc()[:1024],
        _synthetic_doc()[:2048],
        _nonword_ole(),
    ],
)
def test_r04_01_corrupt_ole_never_calls_converter_or_reports_missing(truncated):
    trap = ScriptedConverter("ok", payload_bytes=_synthetic_docx())
    with_trap = import_word(truncated, "sample.doc", STUDY, converter=trap)
    assert with_trap.status == STATUS_FAILED
    assert with_trap.error_category == ERROR_CORRUPT_FILE
    assert with_trap.registry is None
    assert with_trap.manifest()["points"] == 0
    assert with_trap.manifest()["occurrences"] == 0
    assert with_trap.converter_unavailable is False
    assert trap.calls == []

    with patch("crf.import_word.importer.discover_converter", return_value=None):
        without_converter = import_word(truncated, "sample.doc", STUDY)
    assert without_converter.status == STATUS_FAILED
    assert without_converter.error_category == ERROR_CORRUPT_FILE
    assert without_converter.registry is None
    assert without_converter.converter_unavailable is False


@pytest.mark.parametrize(
    "streams",
    [
        {"WordDocument": b"NOT_A_FIB" + b"\x00" * 100, "1Table": b"\x00" * 64},
        {"WordDocument": _fib(w_ident=0x1234) + b"\x00" * 64, "1Table": b"\x00" * 64},
        {"WordDocument": _fib(n_fib=0x0040) + b"\x00" * 64, "1Table": b"\x00" * 64},
        {"WordDocument": _fib() + b"\x00" * 64},
        {"WordDocument": _fib() + b"\x00" * 64, "0Table": b"\x00" * 64},
        {"Workbook": b"\x00" * 64, "1Table": b"\x00" * 64},
    ],
)
def test_r04_01_invalid_word_structure_is_corrupt(streams):
    data = _ole_document(streams)
    info = detect_format(data, "sample.doc")
    assert info.detected == FORMAT_CORRUPT
    report = import_word(data, "sample.doc", STUDY, converter=ScriptedConverter("ok", payload_bytes=_synthetic_docx()))
    assert report.status == STATUS_FAILED
    assert report.error_category == ERROR_CORRUPT_FILE
    assert report.registry is None


def test_r04_01_valid_doc_structures_with_zero_or_one_table():
    one_table = _ole_document({"WordDocument": _fib(flags=0x0200) + b"\x00" * 64, "1Table": b"\x00" * 64})
    zero_table = _ole_document({"WordDocument": _fib(flags=0x0000) + b"\x00" * 64, "0Table": b"\x00" * 64})
    assert detect_format(one_table, "one.doc").detected == FORMAT_DOC
    assert detect_format(zero_table, "zero.doc").detected == FORMAT_DOC
    assert detect_format(one_table, "one.docx").extension_matches is False


def test_r04_01_valid_doc_still_missing_converter_without_backend(monkeypatch):
    data = _synthetic_doc()
    assert detect_format(data, "valid.doc").detected == FORMAT_DOC
    monkeypatch.setattr("crf.import_word.importer.discover_converter", lambda: None)
    report = import_word(data, "valid.doc", STUDY)
    assert report.status == STATUS_FAILED
    assert report.error_category == ERROR_MISSING_CONVERTER
    assert report.converter_unavailable is True
    assert report.registry is None
