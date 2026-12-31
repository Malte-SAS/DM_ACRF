# Room 04 · 输入与输出样例（先于实现定义）

本文件冻结 `crf.import_word` 的输入输出样例；不改动 `crf.parser` / `crf.models` / `crf.storage` / `schema.sql` 及既有公共 API。

## 输入样例（全部为合成资料，生成器见 `evidence/04/make_samples.py`）

|样例|扩展名|内容实质|预期识别|预期结果|
|---|---|---|---|---|
|`sample_crf.docx`|`.docx`|合并表头（跨 3 列）、访视（筛选期/基线期）、体重（kg）、是否用药（○是 ○否）|`DOCX`|`OK`，错误类别空|
|`sample_crf.doc`|`.doc`|由 `sample_crf.docx` 经本机 Word COM 另存为 Word 97-2003 二进制 DOC|`DOC`（OLE2 魔数）|`OK`，经隔离转换后复用 DOCX 解析|
|`sample_crf_swapped.doc`|`.doc`|`sample_crf.docx` 原字节仅改扩展名|`DOCX`（按内容识别）|`OK`，`extension_matches=false`|
|`sample_crf_swapped.docx`|`.docx`|`sample_crf.doc` 原字节仅改扩展名|`DOC`（按内容识别）|`OK`，`extension_matches=false`|
|`corrupt.docx`|`.docx`|随机字节 + ZIP 魔数但缺 OOXML 部件|`CORRUPT`|`FAILED` / `CORRUPT_FILE`|
|`corrupt.doc`|`.doc`|OLE2 魔数 + 截断内容（容器校验失败）|`CORRUPT`|`FAILED` / `CORRUPT_FILE`，不调用转换器|
|`truncated_magic.doc`|`.doc`|仅 8 字节 OLE2 魔数|`CORRUPT`|`FAILED` / `CORRUPT_FILE`，不调用转换器|
|`truncated_partial.doc`|`.doc`|合法 DOC 截断至 2048 字节|`CORRUPT`|`FAILED` / `CORRUPT_FILE`，不调用转换器|
|`nonword_ole.doc`|`.doc`|合法 OLE2 容器但仅含 `Workbook` 流（非 Word 文档）|`CORRUPT`|`FAILED` / `CORRUPT_FILE`，不调用转换器|

## 输出样例（导入清单 `dm-acrf/import-word/manifest/1.0`）

成功：
```json
{
  "schema": "dm-acrf/import-word/manifest/1.0",
  "status": "OK",
  "error_category": "",
  "filename": "sample_crf.doc",
  "detected_format": "DOC",
  "extension_matches": true,
  "original_sha256": "<原件 SHA-256，运行前后一致>",
  "parsed_sha256": "<临时目录转换所得 DOCX SHA-256；DOCX 直读时等于原件>",
  "conversion": {"converter": {"name": "word-com", "kind": "word_com", "version": "16.0", "command": "..."}, "elapsed_ms": 0},
  "temp_cleanup": {"created": true, "cleaned": true, "remaining": []},
  "points": 0,
  "occurrences": 0,
  "field_set": ["是否用药", "体重"],
  "visits": ["筛选期", "基线期"],
  "units": ["kg"],
  "options": ["是", "否"],
  "source_trace": [{"DP_ID": "...", "FIELD": "体重", "SOURCE_FILE": "sample_crf.doc", "SOURCE_TABLE": "T1", "LOCATION": "...", "original_sha256": "...", "parsed_sha256": "..."}]
}
```

失败（三类错误类别互斥）：
```json
{"status": "FAILED", "error_category": "CORRUPT_FILE", "points": 0, "occurrences": 0, "registry": null}
{"status": "FAILED", "error_category": "MISSING_CONVERTER", "points": 0, "occurrences": 0, "registry": null}
{"status": "FAILED", "error_category": "CONVERTER_TIMEOUT", "points": 0, "occurrences": 0, "registry": null}
```

## 调用样例

```python
from crf.import_word import import_word, write_manifest

report = import_word(data, filename, study="ROOM04-SYN-001", temp_root=".tmp/word")
write_manifest(report, "evidence/04/manifests/01.json")
assert report.status == "OK" or report.error_category in {
    "CORRUPT_FILE", "MISSING_CONVERTER", "CONVERTER_TIMEOUT"
}
```

## 边界与约束

- 原件只读：`import_word` 接受 `bytes`，不写回输入路径；`Registry.sha256` 锚定原件 SHA-256，转换摘要另存于 `conversion.converted_sha256` 和 `source_trace[].parsed_sha256`。
- DOC 识别在调用转换器之前完成结构校验：OLE2/CFB 头与扇区对齐、FAT/DIFAT/目录/miniFAT 链、流长度与声明大小一致、`WordDocument` 流存在、FIB `wIdent=0xA5EC` 与 `nFib` 合法、FIB 指示的 `0Table`/`1Table` 表流存在；任一不满足即 `CORRUPT_FILE`，不依赖环境是否安装转换器。
- DOC 转换只在 `tempfile.mkdtemp(prefix="dm_acrf_word_", dir=temp_root)` 创建的独占目录执行，结束后强制清理并记录 `temp_cleanup`。
- 失败报告 `registry=None`、字段集合为空；调用方不得用空 Registry 替代失败结果。
- 转换器发现顺序：`DM_ACRF_DOC_CONVERTER` → LibreOffice (`soffice`/`libreoffice`/`lowriter`) → Windows Word COM；不可用时明确报 `MISSING_CONVERTER`，不静默降级。
