# Room 03 交接说明（HANDOFF）

| 项目 | 内容 |
|---|---|
| 房间 | 03 · 统一数据点与来源契约 |
| 分支与工作目录 | `room/03-registry`，独立克隆 `room3/`（未改 `main`、任务中心、`room2/` 及其他房间） |
| 开发基线 SHA | `c67614136b86d3492fd5f5684bce319b77a5f549`（= `origin/room/03-registry` 快照，提交“Room 03 统一数据点与来源契约”） |
| 依赖房间 SHA | Room 01 `room/01-baseline` `088d1e23300a9343a2f0de1216ca08a5814ca349`：分支与任务中心均**未提供 HANDOFF/REVIEW 签收证明 → 依赖状态：待验证/待复核**。`room/02-review-ui` 为兄弟分支，未继承其产品提交。 |
| 任务中心 SHA | `codex/task-hub` `5e8263be69beff98760fb72cdbe9e5623ff68b09`（只读参考克隆 `repo-hub/`） |
| **产品提交 SHA** | `887fce603a117bdfc5d65d1cc2cc111e04e47de6`（`Room 03：统一数据点与来源契约、迁移校验及测试`，7 个文件，+1077/-0） |
| 文档与证据提交 | 紧随产品提交的本分支提交（`crf/contracts/CONTRACT.md`、`tasks/03/HANDOFF.md`、`tasks/03/evidence/`） |
| 复核状态 | **待独立复核 / 待复审**。下表“审核结论及缺陷号”统一留“待审”，`tasks/03/REVIEW.md` 未创建、留给独立复核人填写。未提 PR、未并集成分支或 `main`。 |

---

## 1. 摘要

- **03-A 已完成**：在 `crf/contracts/` 新增 `registry-contract/2.0` 纯 JSON 规范化契约（不改 `crf/schema.sql`、不改既有公共函数签名），定义逻辑点 `LogicalPoint`、采集场景 `AcquisitionScene`、来源原子 `SourceAtom`、三元多对多关联 `SourceLink`、冻结版本引用 `FrozenRef` 与规则依据 `rules[]`；
  `CONTRACT.md` 给出 Mermaid ER 图、主外键与确定性键、坐标系（`<doc_id>#<xpath>` + 估计页码 + 表格行列）、空值语义（`NULL_SEMANTICS` 随契约输出）与输入输出样例。
- **03-B 已完成**：`from_snapshot` / `to_snapshot` 完成旧快照读入、迁移与再导出；3 个合成场景（一字段两访视、一场景多来源、旧冻结快照读入再导出）逐场景留存前后 JSON、校验报告、差异明细、实测观察值与 CLI 命令日志。
- **03-C 已完成**：`validate()` 校验所有主外键、`blocks.linked`、上下文 `_LOCATION`、规则 ID 与冻结指纹，悬空引用抛 `ContractError(DANGLING_REFERENCE)`；迁移与回导前后来源集合及 PRIMARY 来源集合**完全相等**（`SOURCE_SET_MISMATCH` 捕获差异）；空映射不等于不提交（缺少人工依据的状态抛 `EMPTY_MAPPING_NOT_SUBMITTED`，有 `submission_decision` 的人工 `NOT_SUBMITTED` 允许）。
- **回归**：仓库根 `python -B -m pytest -q` → **68 passed**（基线 49 + 新增 `tests/test_room03_contracts.py` 19 个用例），无失败。

## 2. 开发总监复核表

|目标及清单项|产品 SHA / 依赖 SHA|用例与复现步骤|预期与实测|证据路径|审核结论及缺陷号|
|---|---|---|---|---|---|
|03-A（绘制关系、主外键、坐标系、空值语义）|产品 `887fce60` / 依赖 `088d1e23`（待验证）|阅读 `crf/contracts/CONTRACT.md`；运行 `pytest -q clinical-crf-to-cdisc/tests/test_room03_contracts.py::test_contract_relation_keys_and_example` 与 `::test_coordinate_system_and_rule_basis`|预期：ER 关系与主外键明确，键确定性、JSON 可序列化、坐标为估计且 `doc_id#xpath` 为主键、规则依据登记；实测：PASS，契约样例字段齐全，表格 `row/column` 可回投，页码 `page_estimated=true`|`clinical-crf-to-cdisc/crf/contracts/CONTRACT.md`、`model.py`、`evidence/summary.json`、`evidence/logs/pytest.log`|待审|
|03-B（一字段两访视、一场景多来源、旧快照读入再导出）|产品 `887fce60` / 依赖 `088d1e23`（待验证）|`python -B tasks/03/evidence/tools/make_evidence.py`；对每个场景执行 `python -B -m crf.contracts migrate/export/validate/diff`（完整命令见 `evidence/logs/cli.log`）；另跑测试 `test_same_field_two_visits_keeps_two_sources`、`test_one_scene_multiple_sources`、`test_old_snapshot_migrate_roundtrip_source_set_identical`、`test_legacy_frozen_snapshot_readable_after_unlock_and_edit`|预期：两访视保留 2 条来源；一场景保留主提示+标签/表头或链接选项多来源；旧快照读入再导出来源集合相同、旧冻结快照解锁编辑后仍逐字节可读。实测：场景1 1 点/2 访视/2 PRIMARY 来源（5=5，0 增 0 丢）；场景2 3 场景含 `[HEADER,LABEL,PRIMARY]`×2 与 `[LINKED,LINKED,PRIMARY]`（11=11，0 增 0 丢）；场景3 冻结 V1 `frozen_ref` 写入，归并后体重 2 份不同文档来源，解锁编辑后 `freeze.read` 与旧快照一致（10=10，0 增 0 丢）|`evidence/scenarios/scenario-01-two-visits/`、`scenario-02-scene-multi-source/`、`scenario-03-legacy-frozen/`、`evidence/logs/cli.log`、`evidence/summary.json`、`evidence/logs/pytest.log`|待审|
|03-C（来源集合相同、悬空引用报错、空映射仍待判）|产品 `887fce60` / 依赖 `088d1e23`（待验证）|`python -B -m crf.contracts validate <反例 JSON>`；检查 `evidence/rejections.json` 与 `evidence/positive_decision.json`；运行 `test_empty_mapping_never_means_not_submitted`、`test_dangling_references_rejected`、`test_source_set_mismatch_rejected`、`test_mapping_version_and_rationale_required`、`test_cli_migrate_export_validate_diff`|预期：来源集合完全相同、悬空引用报错、空映射不推断 NOT SUBMITTED；实测：6 个反例全部被拦截（`DANGLING_REFERENCE`×3、`EMPTY_MAPPING_NOT_SUBMITTED`×2、`SOURCE_SET_MISMATCH`×1），空映射所有点 `SUBMISSION_STATUS=UNASSESSED`；提供人工 `submission_decision` 的 `NOT_SUBMITTED` 正例 PASS；68 passed|`evidence/rejections.json`、`evidence/positive_decision.json`、`evidence/scenarios/*/04-diff-before-after.json`、`06-diff-before-roundtrip.json`、`evidence/logs/cli.log`、`evidence/logs/pytest.log`|待审|

### 验收清单逐条关联

|清单项|关联用例与证据|实测|
|---|---|---|
|同字段跨访视保留两条来源|`scenario-01-two-visits`（`07-observations.json`）；`scenario-03-legacy-frozen`（跨文档归并后 2 PRIMARY）；`test_same_field_two_visits_keeps_two_sources`|通过：2 条独立 `LOCATION` 分别归属访视1/访视2，归并后不丢来源|
|旧快照可读|`scenario-03-legacy-frozen`（`01-before-v1.json` → `02-after-contract.json` → `05-roundtrip-v1.json`）；`test_legacy_frozen_snapshot_readable_after_unlock_and_edit`|通过：`freeze.read` V1 精确校验 SHA-256；解锁+编辑后旧快照逐字节一致；再导出来源集合 10=10|
|空映射不等于不提交|`test_empty_mapping_never_means_not_submitted`；`rejections.json`；`positive_decision.json`|通过：无人工依据的 `NOT_SUBMITTED`/`SUBMITTED` 与空映射 `SUBMITTED` 均被拒；人工依据正例通过|

## 3. 环境、版本与工具文档

|项目|实测值 / 说明|证据|
|---|---|---|
|操作系统 / Python | Windows-10-10.0.17763-SP0 / Python 3.13.14（独立 `.venv`，离线 wheel 安装） | `evidence/logs/env.txt` |
|关键依赖 | pydantic 2.12.5、pytest 8.4.2、python-docx 1.2.0、lxml 6.0.2、streamlit 1.69.0、openpyxl 3.1.5、pandas 2.3.3、numpy 2.6.0 | `evidence/logs/env.txt` |
|测试命令 | 仓库根 `TMPDIR=TEMP=TMP=<room3>/.tmp ./.venv/Scripts/python.exe -B -m pytest -q` → **68 passed in 11.50s**（`-v` 日志 68 passed in 11.75s）。独立 TEMP 用于规避系统 `C:\Users\mingxuan.cheng\AppData\Local\Temp\pytest-of-mingxuan.cheng` 的 `WinError 5` 权限问题；产品与测试代码未为此改动 | `evidence/logs/env.txt`、`evidence/logs/pytest.log` |
|工具文档 | Python `sqlite3` 文档 **3.13.18**：*Tutorial*、*Connection objects*（`commit`/`rollback`/`autocommit`/`isolation_level`）、*Module functions*（`sqlite3.connect`）、*Cursor objects*（`execute`/`executescript`），访问日期 **2026-12-31**，<https://docs.python.org/3.13/library/sqlite3.html>；`pytest` 文档 **stable / 8.4.2**：*Get started*、*Explanation/goodpractices*（test discovery）、*Reference/fixtures*（`tmp_path`、`monkeypatch`）、*How-to/assert*（`pytest.raises`），访问日期 **2026-12-31**，<https://docs.pytest.org/en/stable/>。工具文档仅供实现参考，测试阈值以项目验收为准 | `evidence/logs/env.txt` |

## 4. 已做 / 未做

**已做**

1. 阅读任务中心 `README.md`、`tasks/03/README.md`（含 03-A/B/C 执行计划与开发总监复核表）、`PLAN.md`、`BASELINE_README.md`、`START_HERE.md`、`clinical-crf-to-cdisc/SKILL.md`、`STUDY_WORKFLOW.md`、`UAT-01/AUTO_REVIEW.md`、`PHASE1_REGISTRY.md`；核对 `git status`、分支、PR（0 个）与上游签收。
2. 新增 `crf/contracts/`（模型、迁移、校验、CLI、契约说明），零改动既有 `crf/*` 模块与 `schema.sql`。
3. 新增 19 个测试（正例、反例、迁移回归、CLI 复现），全量 68 passed。
4. 生成合成输入、前后 JSON、校验报告、来源集合差异明细、反例明细与完整命令日志。

**未做 / 待验证（如实标注）**

|项|状态|说明|
|---|---|---|
|Room 01 依赖签收核对|**待验证**|`room/01-baseline` 无 `HANDOFF.md`/`REVIEW.md` 签收证明；按接手协议第 3 条仅做契约与模拟/合成测试，不宣称依赖已验收、未从主线同步产品提交|
|与 Room 02 产品合并及集成分支测试|**未执行**|按协议第 6 条仅将产品提交保留在本房间分支；不修改兄弟房间、不提 PR、不覆盖 `main`|
|真实项目数据、真实标准正文、真实数据库|**未使用（按任务边界）**|仅合成 DOCX 与内存 SQLite；下游 SDTM 域/非标准/衍生/不提交仍须人工判定|
|公共契约变更评审|**待评审**|`registry-contract/2.0` 为新增包，既有公共 API 未变；请复核 `CONTRACT.md` §2/§4 的主外键与空值语义后再作为下游统一契约|

## 5. 变更文件清单

**产品提交 `887fce60`**

|文件|性质|说明|
|---|---|---|
|`crf/contracts/model.py`|新增|Pydantic 契约实体（`ContractDocument`、`LogicalPoint`、`AcquisitionScene`、`SourceAtom`、`SourceLink`、`FrozenRef`、`SubmissionDecision`）、确定性键、`NULL_SEMANTICS`、`RULE_BASIS`|
|`crf/contracts/migrate.py`|新增|`from_snapshot` / `to_snapshot` / `source_identities` / `primary_sources`，无损归一化与回导|
|`crf/contracts/validate.py`|新增|`ContractError`、`diff_sources`、`validate`：悬空引用、来源集合、空映射与提交状态、版本匹配|
|`crf/contracts/cli.py`、`__main__.py`|新增|`python -m crf.contracts migrate/export/validate/diff` 可复现命令|
|`crf/contracts/__init__.py`|新增|导出契约公共 API|
|`clinical-crf-to-cdisc/tests/test_room03_contracts.py`|新增|19 个用例，覆盖 03-A/B/C 与清单逐条|

**文档与证据提交（本文件所在提交）**

- `clinical-crf-to-cdisc/crf/contracts/CONTRACT.md`（ER 图、主外键、坐标系、空值语义、规则与冻结引用、样例）
- `tasks/03/HANDOFF.md`（本文件）
- `tasks/03/evidence/README.md`、`tools/make_evidence.py`、`synthetic/`（4 个合成 DOCX 与 manifest）
- `tasks/03/evidence/scenarios/`（3 个场景各 7 份前后/校验/差异/观察 JSON + CLI 产物）
- `tasks/03/evidence/rejections.json`、`positive_decision.json`、`summary.json`
- `tasks/03/evidence/logs/env.txt`、`pytest.log`、`cli.log`

> `.gitignore` 含 `*.doc*`、`*.log`，故合成 DOCX 与日志通过 `git add -f` 纳入；
> `.venv/`、`.tmp/`、`*.sqlite*` 未提交。`tasks/03/REVIEW.md` 留给独立复核人。

## 6. 风险与下一步

- **依赖缺口**：Room 01 无签收证明，本房间结论限于契约与合成场景验证；若复核人认定依赖已验收，可从已通过主线同步产品提交并复跑本房间测试，再更新依赖 SHA。
- **契约评审**：新增 `registry-contract/2.0` 尚未得到开发总监签收；下游 Room 04/05/08/11 应待 `REVIEW.md` 通过后再引用 `frozen_ref`、`source_id`、`scene_id` 与 `NULL_SEMANTICS`。
- **页码估计**：`page` 来自 Word 分页标记估计，跨渲染器可能变化；所有追溯以 `location = <doc_id>#<xpath>` 为准，禁止以页码作主键。
- **下一步建议**：1) 复核人独立复跑三场景与另换一组合成输入抽查；2) 填写 `tasks/03/REVIEW.md`；3) 签收后将 `887fce60` 作为产品提交挑入集成分支，复跑全量回归再提 PR。
