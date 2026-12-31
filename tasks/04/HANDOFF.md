# Room 04 · DOC 与 DOCX 只读导入 · 执行交接

日期：2026-12-31　分支：`room/04-word`　基线：`dc1a001a4da439fb318a36cc54b4d934ee82d665`（main，含 Room03 签收 `ff91226` 与第一批集成签收）

## 1. 依赖与基线核对

- 上游审核总表 `codex/task-hub` `83a3575`：Room01 `bc7c071`、Room02 `c5bc7c5`、Room03 `ff91226` 均技术签收；第一批集成 `dc1a001` 复审通过（90 项及双向归并通过）。Room04 发布派工单 v1（`tasks/04/ROOM04_DISPATCH.md`），在线分支 `room/04-word` 旧发布 `d4b35f0` 未直接使用。
- 独立副本 `room4/` 解压自 `Room04-v1.zip`，按派工单同步 main `dc1a001` 产品及测试，保留房间说明，实测基线 `python -B -m pytest -q --basetemp=.tmp/pytest` → `90 passed`。
- 独立虚拟环境 `room4/.venv` 由 `_wheels` 离线安装 `requirements-phase1.txt`；依赖版本：Python 3.13.14、python-docx 1.2.0、pytest 8.4.2、lxml 6.0.2、pydantic 2.12.5、openpyxl 3.1.5、streamlit 1.69.0。
- 本机转换器：Microsoft Word COM 16.0（`C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE`）；本机无 LibreOffice/soffice。优先级：`DM_ACRF_DOC_CONVERTER` → LibreOffice PATH → Windows Word COM。
- 依赖 SHA：`dc1a001a4da439fb318a36cc54b4d934ee82d665`（main 基线）、`ff91226c9f44fd0c026c768a190466698740f4ea`（Room03 签收）、`83a3575`（派工单 v1 的 task-hub）。

## 2. 产品与文档提交

|类型|提交 SHA|范围|
|---|---|---|
|产品|`e02806bda213bf294bb16d720e0e85e4c538c467`（初版 `ff1c981`，QC 修复 `e02806b`）|`clinical-crf-to-cdisc/crf/import_word/`（6 文件，含 `SAMPLES.md`）、`clinical-crf-to-cdisc/tests/test_room04_import_word.py`|
|文档与证据|`0f148f0`、`eb1a5f0`、本次证据与 HANDOFF 修订提交（见 `git rev-parse HEAD`）|`tasks/04/{README.md,ROOM04_DISPATCH.md,HANDOFF.md}`、`evidence/04/`（生成器、合成输入、逐次清单、差异明细、日志）|

未改动 `crf/parser.py`、`crf/models.py`、`crf/storage.py`、`crf/schema.sql` 及既有公共 API；未触碰 main、任务中心与其他 Room。

## 3. 逐例交接表（审核列保留待审）

|目标及清单项|产品 SHA / 依赖 SHA|用例与复现步骤|预期与实测|证据路径|审核结论及缺陷号|
|---|---|---|---|---|---|
|04-A|`e02806b` / `dc1a001`|`python -B evidence/04/make_samples.py` 生成同内容 DOC/DOCX（合并表头 gridSpan=3、访视筛选期、体重（kg）、是否用药 ○是 ○否）、互换扩展名与损坏样例；`python -B evidence/04/make_evidence.py` 逐份识别与导入，比对运行前后 SHA-256|预期：按内容识别 DOCX/DOC/CORRUPT，互换扩展名 `extension_matches=false`，原件 SHA-256 不变，DOC 仅在独占临时目录转换。实测：6 份全部符合；`sample_crf.docx`→DOCX OK，`sample_crf.doc`→DOC OK（Word COM 16.0，转换 3.07s），`sample_crf_swapped.doc`→DOCX OK，`sample_crf_swapped.docx`→DOC OK，`corrupt.docx`→CORRUPT、`corrupt.doc`→DOC 但转换失败均归 `CORRUPT_FILE`；运行前后全部原件哈希一致|`evidence/04/samples/samples.json`、`evidence/04/results/04-A/detection.json`、`evidence/04/results/04-A/*.manifest.json`|待审|
|04-B|`e02806b` / `dc1a001`|`python -B evidence/04/make_evidence.py`：真实 Word COM 转换（DOC）与 DIRECT DOCX 逐格比对；另以 `ScriptedConverter` 模拟转换产出同内容 DOCX 分列比对；核对表头、合并范围、访视、字段、单位、选项与来源追溯|预期：两份字段集合一致，单列来源差异；两路来源可追溯到各自原件与表格位置。实测：真实与模拟两路 `field_set_diff` 空、`dp_id_diff` 空、`content_diff` 空、`merge_range_diff` 空；合并范围 `gridSpan=3` 一致；访视 `筛选期`、单位 `kg`、选项 `是/否` 一致；`source_columns_changed` 仅 `SOURCE_FILE` 与 `original_sha256`（8 条×2 列），`SOURCE_TABLE=T1`、`LOCATION` 与各原件哈希可在 `source_trace` 追溯|`evidence/04/results/04-B/real-diff.json`、`real-grid.json`、`simulated-diff.json`、`split-real-vs-simulated.json`、`real-*.manifest.json`、`simulated-doc.manifest.json`|待审|
|04-C|`e02806b` / `dc1a001`|`python -B evidence/04/make_evidence.py`：损坏 DOCX/DOC、`ScriptedConverter("missing")` 与 `DM_ACRF_DOC_CONVERTER=none`、`ScriptedConverter("timeout")`、转换器产出损坏、随后重试正常 DOC|预期：损坏、超时、缺转换器各有错误类别，临时文件清理，无残留成功记录，正常重试可导入。实测：三类错误类别恰好为 `CORRUPT_FILE`、`MISSING_CONVERTER`、`CONVERTER_TIMEOUT`；6 例失败均 `status=FAILED`、`registry=None`、`points=0`、`occurrences=0`、`temp_cleanup.cleaned=true`；`temp_root_remaining=[]`；正常重试 `OK`（8 points / 8 occurrences，临时目录已清理）|`evidence/04/results/04-C/summary.json`、`evidence/04/results/04-C/*.manifest.json`、`evidence/04/results/evidence_summary.json`|待审|

全量回归：`python -B -m pytest -q --basetemp=.tmp/pytest` → `104 passed in 41.99s`（基线 90 + 新增 14，含真实 Word COM 合成样例对专项）；日志 `evidence/04/results/regression.log`。使用 `--basetemp` 规避系统 TEMP 的 WinError 5 权限问题，未改动 pytest.ini。

QC 修复（提交 `e02806b`）：初版 Word COM 脚本仅调用 `Quit(0)` 与 `ReleaseComObject`，在 Windows 上残留无界面 WINWORD 进程（13 次转换后残留 33 个）。改为记录转换前后 WINWORD PID 差集，在 finally 中 `Quit` + GC 后仅终止本次新增且无窗口标题的 WINWORD 实例，绝不触碰用户已有 Word 会话；修复后全链路（样例生成 + 证据脚本 + 全量回归，约 13 次真实转换）零残留，仅保留用户预先打开的 Word 会话（PID 17160）。

## 4. 已做 / 未做 / 风险

**已做**
- `crf/import_word/detect.py`：OLE2 魔数 `D0CF11E0A1B11AE1` 与 OOXML 包结构识别，扩展名仅作一致性标记；返回原件 SHA-256 与大小。
- `crf/import_word/converter.py`：可插拔转换器（LibreOffice headless 独立 UserInstallation、Windows Word COM 只读副本禁宏、测试用 `ScriptedConverter`），子进程隔离 + 超时 + 版本记录。
- `crf/import_word/importer.py`：`import_word` 只读入口、三类互斥错误类别、`ImportReport`、导入清单 `dm-acrf/import-word/manifest/1.0`、`write_manifest`、`compare_reports`；DOC 转换后复用 `crf.parser.parse`，`Registry.sha256` 锚定原件，转换摘要另存。
- 合成样例、输入输出契约 `SAMPLES.md`、可重跑生成器与证据脚本、14 个新增测试。

**未做 / 待验证**
- LibreOffice 后端仅实现，本机无 soffice，真实 LibreOffice 转换标**待验证**；未提供 LibreOffice 转换实测证据。
- 真实转换进程超时未触发（仅以 `ScriptedConverter("timeout")` 模拟），避免残留 Word 进程；真实超时清理标**待验证**。
- 未接入 Streamlit UI / SQLite 持久化（超出 Room04 授权范围，公共契约不变）。
- 审核结论与 `tasks/04/REVIEW.md` 由独立复核人填写，执行者保留「待审」。

**风险**
- Word COM 依赖本机 Office 安装；无转换器与无 Office 环境下 DOC 明确报 `MISSING_CONVERTER`，DOCX 直读不受影响。
- 转换器返回的 DOCX 结构由本地转换器决定；本次合成样例两路逐格一致，其他复杂版式仍需逐份复核 `source_trace` 与 QC。
- Word COM 打开损坏 DOC 可能弹出错误并输出中文提示；已设置 `DisplayAlerts=0` 与 `AutomationSecurity=3`，超时与异常路径均清理独占临时目录；正常路径已回收本次新建的无界面 WINWORD 进程，真实超时路径的进程回收仍标待验证。

## 5. 变更文件清单

- 产品：`clinical-crf-to-cdisc/crf/import_word/{__init__.py,detect.py,converter.py,importer.py,SAMPLES.md}`、`clinical-crf-to-cdisc/tests/test_room04_import_word.py`
- 文档与证据：`tasks/04/{README.md,ROOM04_DISPATCH.md,HANDOFF.md}`、`evidence/04/{make_samples.py,make_evidence.py,.gitignore}`、`evidence/04/samples/*`、`evidence/04/results/*`

## 6. 下一步

1. 推送 `room/04-word` 至 origin，交由独立复核人按 `tasks/04/README.md` 复跑并填写 `tasks/04/REVIEW.md` 与 `REVIEWS.md`。
2. 如需扩展 LibreOffice 实测，可在装有 soffice 的环境执行 `DM_ACRF_DOC_CONVERTER=soffice python -B evidence/04/make_evidence.py` 复跑并补证据。
3. 正式签收后再由集成负责人将产品提交带入从最新 main 创建的独立集成分支；本房间不覆盖 main。
