# clinical-crf-to-cdisc · 第一阶段

在 Windows PowerShell 中进入本目录，建议使用 Python 3.13。SQLite 随 Python 提供。PyMuPDF 供后续 PDF 阶段使用。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

输入研究编号、上传空白 DOCX，点击解析。核对表单和数据点，选中逻辑点填写修订人及原因，保存后下载 Registry 与 QC 两份 UTF-8 JSON。下载时为每次快照选新文件名。默认本地单用户，数据库 registry.sqlite 包含明文原始片段与修改记录，使用受控目录并备份。仅处理可信空白模板。

## 数据流

- crf/parser.py 用 python-docx 打开内存副本，用 lxml 顺序遍历正文 XML。blocks 记录表格与段落、合并属性及跨列 linked 路径。标题 1 或“表单：”划分表单，下级标题或“章节：”划分章节，访视数字标题、筛选期及基线期更新场景。
- crf/models.py 中 points 保存逻辑点，occurrences 保存采集场景。rows 每次采集一行，SOURCE_FIELD 与 SOURCE_PROMPT 保留解析时的字段及提示，FIELD 为可编辑名称。映射数组默认空，配对关系以 points 下的 mappings 为准。crf/interfaces.py 仅约定后续接口，默认 CDASHIG 2.3，SDTMIG 未配置。未运行任何映射。
- crf/schema.sql 定义七表。crf/storage.py 按研究、文件名和 SHA-256 分开保存来源版本，相同输入复用首次解析。修改用修订号检测冲突，review_history 保存前后值与 UTC 时间。原始 DOCX 需单独保管。算法升级重解析时另建数据库并保留旧库。
- crf/qc.py 输出 code、location 及适用的 dp。UNKNOWN_TABLE、EMPTY_FIELD、DUPLICATE、UNKNOWN_TYPE、OPTIONS_INCOMPLETE、TRACE_MISSING 分别提示未识别表、空字段、重复候选、未知类型、选项缺失、追溯异常。CHECK_XML 需人工核对，NO_POINTS 需排查结构。ESTIMATED_PAGES 始终提示未渲染分页。

## 复核边界

页码从 1 起按显式及缓存分页标记估算，自动换页、重复标记和段内换页可能造成偏差。定位以原文件指纹和正文 XPath 为准。文本框按 XML 顺序读取，嵌套表格按独立表编号。未做 OCR、页眉页脚和完整控件语义解析。普通说明、表头、空单元格可能成为候选。简单同行选项可拼接，矩阵、多问题段落及自定义符号需要逐项核对。

逻辑 ID 依据研究、章节、字段、类型、选项和单位生成，空名加来源路径。跨表单同名字段可能误合并，表达不同的同一问题可能分开。界面仅支持逻辑点级编辑，遇到误合并先保留待审。QC 是启发式检查，不能证明提取完整。当前无标准化 Word、aCRF PDF 或 Unique CRF 生成。
