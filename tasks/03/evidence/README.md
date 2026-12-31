# Room 03 交付证据索引

所有输入均为合成 DOCX（`synthetic/`，仅用 `python-docx` 在内存中生成），数据库为独立临时 SQLite（`:memory:`），
未使用真实项目数据、标准受限正文、真实数据库或密钥；原始文件只读。

## 目录

|路径|内容|
|---|---|
|`../HANDOFF.md`|交接表（03-A/B/C 逐例填报，审核列留“待审”）|
|`logs/env.txt`|环境、依赖版本、工具文档章节与访问日期、测试命令|
|`logs/pytest.log`|仓库根目录 `python -B -m pytest -v -p no:cacheprovider --basetemp=...` 完整输出：**71 passed**（原 49 + 首轮 19 + R03-01~03 整改 3）|
|`logs/cli.log`|三场景 `migrate/export/validate/diff`、R03-01~03 与对照反例 `validate` 的实际命令输出|
|`logs/probe03-rerun.log`|审核中心 `tasks/03/probe03.py` 原样复跑输出（4 项均符合修复验收）|
|`synthetic/`|4 个合成 DOCX 与 `manifest.json`（含字节数与 SHA-256）|
|`tools/make_evidence.py`|一键生成全部合成输入、前后 JSON、差异与反例的可重跑脚本|
|`scenarios/<场景>/00-frozen-event.json`、`00-frozen-events.json`|场景 3 的 `registry_event` FREEZE 行与可信事件清单（`--frozen-events` 输入）|
|`scenarios/<场景>/01-before-v1.json`|旧快照（Phase 1 `workflow.snapshot` 或 `freeze.read` 原样输出）|
|`scenarios/<场景>/02-after-contract.json`|统一契约 `registry-contract/2.0` JSON（场景 3 含 `frozen_events`）|
|`scenarios/<场景>/03-validation.json`|契约校验报告（实体计数、来源数、空映射清单、冻结事件核验状态、规则列表）|
|`scenarios/<场景>/04-diff-before-after.json`|迁移前后来源集合差异明细|
|`scenarios/<场景>/05-roundtrip-v1.json`|契约再导出为 Phase 1 快照 JSON|
|`scenarios/<场景>/06-diff-before-roundtrip.json`|旧快照读入再导出前后来源集合差异明细|
|`scenarios/<场景>/07-observations.json`|场景专属实测值（访视、角色、来源地址、冻结指纹等）|
|`rejections.json`|11 个反例的实际错误码与明细（含 R03-02 内部矛盾与外部冲突、R03-03 重复关联）|
|`r03_02_independent_check.json`|R03-02 复审对照：无外部资料 `UNVERIFIED`、独立匹配 `PASS/VERIFIED`、同步改写仍 `UNVERIFIED`、外部冲突 `FROZEN_EVENT_MISMATCH`|
|`positive_decision.json`|有人工依据的 `NOT_SUBMITTED` 正例校验报告及导出→回读决策往返证据（R03-01）|
|`summary.json`|汇总：合成输入指纹、三场景校验与差异、反例结果|

## 一键复现

在 `room3/`（独立检出，分支 `room/03-registry`）执行：

```bash
./.venv/Scripts/python.exe -B tasks/03/evidence/tools/make_evidence.py
PYTHONPATH=clinical-crf-to-cdisc ./.venv/Scripts/python.exe -B -m crf.contracts migrate \
  tasks/03/evidence/scenarios/scenario-01-two-visits/01-before-v1.json \
  tasks/03/evidence/scenarios/scenario-01-two-visits/cli-after.json
PYTHONPATH=clinical-crf-to-cdisc ./.venv/Scripts/python.exe -B -m crf.contracts export \
  tasks/03/evidence/scenarios/scenario-01-two-visits/cli-after.json \
  tasks/03/evidence/scenarios/scenario-01-two-visits/cli-roundtrip.json
PYTHONPATH=clinical-crf-to-cdisc ./.venv/Scripts/python.exe -B -m crf.contracts validate \
  tasks/03/evidence/scenarios/scenario-01-two-visits/cli-after.json
PYTHONPATH=clinical-crf-to-cdisc ./.venv/Scripts/python.exe -B -m crf.contracts diff \
  tasks/03/evidence/scenarios/scenario-01-two-visits/01-before-v1.json \
  tasks/03/evidence/scenarios/scenario-01-two-visits/cli-after.json
PYTHONPATH=clinical-crf-to-cdisc ./.venv/Scripts/python.exe -B -m crf.contracts validate \
  tasks/03/evidence/scenarios/scenario-03-legacy-frozen/02-after-contract.json \
  --frozen-events tasks/03/evidence/scenarios/scenario-03-legacy-frozen/00-frozen-events.json \
  --require-verified
TMPDIR=TEMP=TMP="$PWD/.tmp" ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp="$PWD/.tmp/fresh"
```

## 差异明细（摘要）

|场景|旧快照来源数|契约来源数|新增/丢失|PRIMARY 来源数|实测结论|
|---|---:|---:|---|---:|---|
|`scenario-01-two-visits`|5|5|0 / 0|2 → 2|1 个规范点、访视1/访视2 各 1 条来源，均为 `UNASSESSED`|
|`scenario-02-scene-multi-source`|11|11|0 / 0|3 → 3|矩阵场景含 PRIMARY+LABEL+HEADER；问题场景含 PRIMARY+2×LINKED|
|`scenario-03-legacy-frozen`|10|10|0 / 0|4 → 4|冻结 V1 带 `frozen_ref`；归并后体重规范点保留 2 份不同文档来源；解锁编辑后旧快照逐字节一致|

反例拦截：`DANGLING_REFERENCE`（悬空 link.source_id / source_ids / rule_ref）、
`EMPTY_MAPPING_NOT_SUBMITTED`（空映射推断 NOT_SUBMITTED、无人工依据的 SUBMITTED）、
`SOURCE_SET_MISMATCH`（注入来源）、`FROZEN_EVENT_MISMATCH`（冻结版本/摘要内部矛盾或与独立事件冲突）、
`DUPLICATE_LINK`（link_id 或业务关联组合重复）。内嵌 `frozen_events` 仅作内部一致性检查，
无独立事件时 `status=UNVERIFIED`、`--require-verified` 返回非 0。详见 `rejections.json`、
`r03_02_independent_check.json` 与 `logs/cli.log`。
