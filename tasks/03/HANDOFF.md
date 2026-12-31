# Room 03 交接说明（HANDOFF）

| 项目 | 内容 |
|---|---|
| 房间 | 03 · 统一数据点与来源契约 |
| 分支与工作目录 | `room/03-registry`，独立克隆 `room3/`（未改 `main`、任务中心、`room2/` 及其他房间） |
| 开发基线 SHA | `c67614136b86d3492fd5f5684bce319b77a5f549`（= `origin/room/03-registry` 快照，提交“Room 03 统一数据点与来源契约”） |
| 依赖房间 SHA | Room 01 `room/01-baseline` `088d1e23300a9343a2f0de1216ca08a5814ca349`：分支与任务中心均**未提供 HANDOFF/REVIEW 签收证明 → 依赖状态：待验证/待复核**。`room/02-review-ui` 为兄弟分支，未继承其产品提交。 |
| 任务中心 SHA | `codex/task-hub` `3ea7157a16ccfb92eae953020aced6bf274a9dbc`（`REVIEWS.md` / `AGENTS.md` / `tasks/03/REVIEW.md`，只读核对；审核中心 2026-12-31 对 `d27fa79` 复审结论：R03-01、R03-03 关闭，R03-02 部分修复仍阻断，未签收） |
| **产品提交 SHA（最新）** | `898e43500db1d76b8da6e2a0025cdefa6c9e7671`（`Room 03：R03-02 区分内部一致性与独立冻结事件核验（API/CLI 同步）`，4 个文件，+116/-36）；历史产品提交：`2aeeccb`（初审整改 R03-01~03）、`887fce6`（首轮） |
| 文档与证据提交 | 首轮 `ec92540`；初审整改 `d27fa79`；本次复审整改紧随产品提交的本分支提交（`CONTRACT.md`、`HANDOFF.md`、`evidence/` 重生成证据与 CLI/pytest/probe03 复跑日志） |
| 复核状态 | **R03-01、R03-03 已由审核关闭；R03-02 剩余阻断已修复并提交推送，等待复审**。仅执行者记录修复与验证；`tasks/03/REVIEW.md`、`codex/task-hub/REVIEWS.md` 的审核结论与签收状态未作任何修改，下表审核列仍留“待审”。未提 PR、未并集成分支或 `main`。 |

---

## 1. 摘要

- **03-A 已完成**：在 `crf/contracts/` 新增 `registry-contract/2.0` 纯 JSON 规范化契约（不改 `crf/schema.sql`、不改既有公共函数签名），定义逻辑点 `LogicalPoint`、采集场景 `AcquisitionScene`、来源原子 `SourceAtom`、三元多对多关联 `SourceLink`、冻结版本引用 `FrozenRef` 与规则依据 `rules[]`；
  `CONTRACT.md` 给出 Mermaid ER 图、主外键与确定性键、坐标系（`<doc_id>#<xpath>` + 估计页码 + 表格行列）、空值语义（`NULL_SEMANTICS` 随契约输出）与输入输出样例。
- **03-B 已完成**：`from_snapshot` / `to_snapshot` 完成旧快照读入、迁移与再导出；3 个合成场景（一字段两访视、一场景多来源、旧冻结快照读入再导出）逐场景留存前后 JSON、校验报告、差异明细、实测观察值与 CLI 命令日志。
- **03-C 已完成**：`validate()` 校验所有主外键、`blocks.linked`、上下文 `_LOCATION`、规则 ID 与冻结指纹，悬空引用抛 `ContractError(DANGLING_REFERENCE)`；迁移与回导前后来源集合及 PRIMARY 来源集合**完全相等**（`SOURCE_SET_MISMATCH` 捕获差异）；空映射不等于不提交（缺少人工依据的状态抛 `EMPTY_MAPPING_NOT_SUBMITTED`，有 `submission_decision` 的人工 `NOT_SUBMITTED` 允许）。
- **初审整改（产品 `2aeeccb`）**：按审核中心 `tasks/03/REVIEW.md` 逐条修复 R03-01（NOT_SUBMITTED 人工依据导出丢失）、R03-02（冻结版本/摘要无事件核验）、R03-03（重复关联未拒绝），补齐 3 条回归用例；复审已关闭 R03-01、R03-03，详见 §7。
- **复审整改（产品 `898e435`）**：R03-02 剩余阻断——内嵌 `frozen_events[]` 不得自证 `VERIFIED`。现区分内部一致性检查与独立事件核验：内嵌记录只检矛盾，只有外部可信事件（API 参数 / CLI `--frozen-events` / `registry_event` 导出）匹配 `version + sha256` 才标 `VERIFIED`，无独立依据保持 `UNVERIFIED`；补充 API/CLI 同步改写、外部冲突、独立匹配与无外部资料回归用例，详见 §8。
- **回归**：仓库根 `python -B -m pytest -q -p no:cacheprovider --basetemp=<全新空目录>` → **71 passed**（基线 49 + 首轮 19 + 整改 3），无失败；审核脚本 `probe03.py` 原样复跑 4 项均符合修复验收。

## 2. 开发总监复核表

|目标及清单项|产品 SHA / 依赖 SHA|用例与复现步骤|预期与实测|证据路径|审核结论及缺陷号|
|---|---|---|---|---|---|
|03-A（绘制关系、主外键、坐标系、空值语义）|产品 `898e435` / 依赖 `088d1e23`（待验证）|阅读 `crf/contracts/CONTRACT.md`；运行 `pytest -q clinical-crf-to-cdisc/tests/test_room03_contracts.py::test_contract_relation_keys_and_example` 与 `::test_coordinate_system_and_rule_basis`|预期：ER 关系与主外键明确，键确定性、JSON 可序列化、坐标为估计且 `doc_id#xpath` 为主键、规则依据登记；实测：PASS，契约样例字段齐全，表格 `row/column` 可回投，页码 `page_estimated=true`|`clinical-crf-to-cdisc/crf/contracts/CONTRACT.md`、`model.py`、`evidence/summary.json`、`evidence/logs/pytest.log`|待审|
|03-B（一字段两访视、一场景多来源、旧快照读入再导出）|产品 `898e435` / 依赖 `088d1e23`（待验证）|`python -B tasks/03/evidence/tools/make_evidence.py`；对每个场景执行 `python -B -m crf.contracts migrate/export/validate/diff`（完整命令见 `evidence/logs/cli.log`）；另跑测试 `test_same_field_two_visits_keeps_two_sources`、`test_one_scene_multiple_sources`、`test_old_snapshot_migrate_roundtrip_source_set_identical`、`test_legacy_frozen_snapshot_readable_after_unlock_and_edit`|预期：两访视保留 2 条来源；一场景保留主提示+标签/表头或链接选项多来源；旧快照读入再导出来源集合相同、旧冻结快照解锁编辑后仍逐字节可读。实测：场景1 1 点/2 访视/2 PRIMARY 来源（5=5，0 增 0 丢）；场景2 3 场景含 `[HEADER,LABEL,PRIMARY]`×2 与 `[LINKED,LINKED,PRIMARY]`（11=11，0 增 0 丢）；场景3 冻结 V1 `frozen_ref` 写入，归并后体重 2 份不同文档来源，解锁编辑后 `freeze.read` 与旧快照一致（10=10，0 增 0 丢）|`evidence/scenarios/scenario-01-two-visits/`、`scenario-02-scene-multi-source/`、`scenario-03-legacy-frozen/`、`evidence/logs/cli.log`、`evidence/summary.json`、`evidence/logs/pytest.log`|待审|
|03-C（来源集合相同、悬空引用报错、空映射仍待判）|产品 `898e435` / 依赖 `088d1e23`（待验证）|`python -B -m crf.contracts validate <反例 JSON>`；检查 `evidence/rejections.json` 与 `evidence/positive_decision.json`；运行 `test_empty_mapping_never_means_not_submitted`、`test_dangling_references_rejected`、`test_source_set_mismatch_rejected`、`test_mapping_version_and_rationale_required`、`test_cli_migrate_export_validate_diff`|预期：来源集合完全相同、悬空引用报错、空映射不推断 NOT SUBMITTED；实测：11 个反例全部被拦截（`DANGLING_REFERENCE`×3、`EMPTY_MAPPING_NOT_SUBMITTED`×2、`SOURCE_SET_MISMATCH`×1、`FROZEN_EVENT_MISMATCH`×3、`DUPLICATE_LINK`×2），空映射所有点 `SUBMISSION_STATUS=UNASSESSED`；提供人工 `submission_decision` 的 `NOT_SUBMITTED` 正例 PASS 且导出→回读依据完整；内嵌事件不再自证 VERIFIED，外部事件匹配才 VERIFIED；71 passed|`evidence/rejections.json`、`evidence/positive_decision.json`、`evidence/scenarios/*/04-diff-before-after.json`、`06-diff-before-roundtrip.json`、`evidence/logs/cli.log`、`evidence/logs/pytest.log`|待审|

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
|测试命令 | 仓库根 `PYTHONPATH=clinical-crf-to-cdisc ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp=<全新空目录>` → **71 passed in 12.90s**（`-v` 日志 **71 passed in 12.37s**）。独立 TEMP/basetemp 用于规避系统 `C:\Users\mingxuan.cheng\AppData\Local\Temp\pytest-of-mingxuan.cheng` 的 `WinError 5` 权限问题；产品与测试代码未为此改动 | `evidence/logs/env.txt`、`evidence/logs/pytest.log` |
|工具文档 | Python `sqlite3` 文档 **3.13.18**：*Tutorial*、*Connection objects*（`commit`/`rollback`/`autocommit`/`isolation_level`）、*Module functions*（`sqlite3.connect`）、*Cursor objects*（`execute`/`executescript`），访问日期 **2026-12-31**，<https://docs.python.org/3.13/library/sqlite3.html>；`pytest` 文档 **stable / 8.4.2**：*Get started*、*Explanation/goodpractices*（test discovery）、*Reference/fixtures*（`tmp_path`、`monkeypatch`）、*How-to/assert*（`pytest.raises`），访问日期 **2026-12-31**，<https://docs.pytest.org/en/stable/>。工具文档仅供实现参考，测试阈值以项目验收为准 | `evidence/logs/env.txt` |

## 4. 已做 / 未做

**已做**

1. 阅读任务中心 `README.md`、`tasks/03/README.md`（含 03-A/B/C 执行计划与开发总监复核表）、`PLAN.md`、`BASELINE_README.md`、`START_HERE.md`、`clinical-crf-to-cdisc/SKILL.md`、`STUDY_WORKFLOW.md`、`UAT-01/AUTO_REVIEW.md`、`PHASE1_REGISTRY.md`；核对 `git status`、分支、PR（0 个）与上游签收。
2. 新增 `crf/contracts/`（模型、迁移、校验、CLI、契约说明），零改动既有 `crf/*` 模块与 `schema.sql`。
3. 新增测试：首轮 19 个（正例、反例、迁移回归、CLI 复现）+ 整改 3 个（R03-01~03 专项回归），共 22 个，全量 71 passed。
4. 生成合成输入、前后 JSON、校验报告、来源集合差异明细、反例明细与完整命令日志。

**未做 / 待验证（如实标注）**

|项|状态|说明|
|---|---|---|
|Room 01 依赖签收核对|**待验证**|`room/01-baseline` 无 `HANDOFF.md`/`REVIEW.md` 签收证明；按接手协议第 3 条仅做契约与模拟/合成测试，不宣称依赖已验收、未从主线同步产品提交|
|与 Room 02 产品合并及集成分支测试|**未执行**|按协议第 6 条仅将产品提交保留在本房间分支；不修改兄弟房间、不提 PR、不覆盖 `main`|
|真实项目数据、真实标准正文、真实数据库|**未使用（按任务边界）**|仅合成 DOCX 与内存 SQLite；下游 SDTM 域/非标准/衍生/不提交仍须人工判定|
|公共契约变更评审|**待评审**|`registry-contract/2.0` 为新增包，既有公共 API 未变；请复核 `CONTRACT.md` §2/§4 的主外键与空值语义后再作为下游统一契约|

## 5. 变更文件清单

**产品提交 `887fce60`（首轮）+ `2aeeccb`（初审 R03-01~03）+ `898e435`（复审 R03-02 独立核验）**

|文件|性质|说明|
|---|---|---|
|`crf/contracts/model.py`|新增/整改|Pydantic 契约实体（`ContractDocument`、`LogicalPoint`、`AcquisitionScene`、`SourceAtom`、`SourceLink`、`FrozenRef`、`FrozenEvent`（可选 `study`）、`SubmissionDecision`）、确定性键、`NULL_SEMANTICS`、`RULE_BASIS`（含 `RULE:FROZEN_EVENT_V1`）|
|`crf/contracts/migrate.py`|新增/整改|`from_snapshot`（支持 `frozen_events`）/ `to_snapshot`（完整导出 `submission_decision`）/ `source_identities` / `primary_sources`|
|`crf/contracts/validate.py`|新增/整改|`ContractError`、`diff_sources`、`validate`：悬空引用、来源集合、空映射语义、内嵌一致性检查与独立冻结事件核验（`FROZEN_EVENT_MISMATCH`）、关联唯一性（`DUPLICATE_LINK`）；报告含 `frozen_event_verification/source/internal_consistency`|
|`crf/contracts/events.py`|整改新增|`frozen_events_from_db` / `events_from_payload` / `load_frozen_events` 可信冻结事件入口|
|`crf/contracts/cli.py`、`__main__.py`|新增/整改|`python -m crf.contracts migrate/export/validate/diff`；`--frozen-events` 独立核验与 `--require-verified` 严格模式|
|`crf/contracts/__init__.py`|新增/整改|导出契约公共 API（含事件入口与 `FrozenEvent`）|
|`clinical-crf-to-cdisc/tests/test_room03_contracts.py`|新增/整改|22 个用例：首轮 19 个覆盖 03-A/B/C，R03-01~03 专项回归 3 个（R03-02 用例扩充为 API + CLI 同步改写/外部冲突/独立匹配/无外部资料）|

**文档与证据提交（含本文件所在提交）**

- `clinical-crf-to-cdisc/crf/contracts/CONTRACT.md`（ER 图、主外键、坐标系、空值语义、规则与冻结事件核验、样例）
- `tasks/03/HANDOFF.md`（本文件）
- `tasks/03/evidence/README.md`、`tools/make_evidence.py`、`synthetic/`（4 个合成 DOCX 与 manifest）
- `tasks/03/evidence/scenarios/`（3 个场景前后/校验/差异/观察 JSON；场景 3 附 `00-frozen-events.json`）
- `tasks/03/evidence/rejections.json`、`r03_02_independent_check.json`、`positive_decision.json`、`summary.json`
- `tasks/03/evidence/logs/env.txt`、`pytest.log`、`cli.log`、`probe03-rerun.log`

> `.gitignore` 含 `*.doc*`、`*.log`，故合成 DOCX 与日志通过 `git add -f` 纳入；
> `.venv/`、`.tmp/`、`*.sqlite*` 未提交。`tasks/03/REVIEW.md` 留给独立复核人。

## 6. 风险与下一步

- **依赖缺口**：审核中心 `tasks/01/REVIEW.md` 记录 `bc7c071` 技术测试通过但「待总监独立签收」，`tasks/02/REVIEW.md` 亦待核实 Room 01 签收；故本房间依赖状态仍为「待验证」，结论限于契约与合成场景验证。若复核人认定依赖已验收，可从已通过主线同步产品提交并复跑本房间测试，再更新依赖 SHA。
- **契约评审**：新增 `registry-contract/2.0` 尚未得到开发总监签收；下游 Room 04/05/08/11 应待 `REVIEW.md` 通过后再引用 `frozen_ref`、`source_id`、`scene_id` 与 `NULL_SEMANTICS`。
- **页码估计**：`page` 来自 Word 分页标记估计，跨渲染器可能变化；所有追溯以 `location = <doc_id>#<xpath>` 为准，禁止以页码作主键。
- **下一步建议**：1) 复核人独立复跑三场景与 `probe03.py`（含同步改写/外部冲突/独立匹配/无外部资料）；2) 在审核中心填写 `tasks/03/REVIEW.md` 与 `REVIEWS.md`；3) 签收后将 `898e435` 作为产品提交挑入集成分支，复跑全量回归再提 PR。

## 7. 审核整改记录（R03-01 ~ R03-03）

**审核来源**：`codex/task-hub` `9a072fc3bfff603ff8f54610aa3da33f5a30c711` → `REVIEWS.md`（Room 03 行：2026-12-31，`ec92540`，退回整改，未签收）、`tasks/03/REVIEW.md`、`tasks/03/probe03.py`、`probe03.log`；同时按 `AGENTS.md` 阅读上游 `tasks/01/REVIEW.md`（`bc7c071` 技术通过、待总监独立签收）与 `tasks/02/REVIEW.md`（`c5bc7c5` 技术复审通过、R02-01 关闭、待核实 Room01 签收）。上游依赖签收状态仍如实标「待验证」。

**整改产品提交**：`2aeeccbad04d44e632cb256906bb3b95ab72e704`。仅执行者修复与复跑，未修改审核结论、未代替审核人签收、未改动 `codex/task-hub` 或其他房间分支。

| 缺陷 | 修复与提交 | 复跑命令 | 结果与证据 |
|---|---|---|---|
| **R03-01 高 T5**：`to_snapshot` 导出 `NOT_SUBMITTED` 丢失 `submission_decision`，再读报 `EMPTY_MAPPING_NOT_SUBMITTED` | `2aeeccb`：`migrate.py:to_snapshot` 在 `submission_decision is not None` 时完整导出 `status/actor/reason/basis/rule_ref`；`from_snapshot` 兼容旧快照缺失该字段为 `None`；`CONTRACT.md` §4 明确往返语义 | `pytest -q clinical-crf-to-cdisc/tests/test_room03_contracts.py::test_r03_01_not_submitted_decision_roundtrip`；`PYTHONPATH=clinical-crf-to-cdisc ./.venv/Scripts/python.exe -B -m crf.contracts export/migrate/validate`（见 `logs/cli.log` §R03-01） | 测试 1 passed；导出 decision 与输入逐字段一致，回读 `validate` `PASS`；旧数据缺字段仍可读且无依据状态仍被 `EMPTY_MAPPING_NOT_SUBMITTED` 拒绝。`evidence/positive_decision.json`、`evidence/logs/cli.log`、`evidence/logs/probe03-rerun.log` |
| **R03-02 高 T4**：`frozen_ref.version` 改为 999999 仍通过，无法确认冻结事件存在 | `2aeeccb`：新增 `crf/contracts/events.py`（`frozen_events_from_db` 从 append-only `registry_event` 导出 FREEZE 行，`load_frozen_events`/`events_from_payload` 读取可信事件）；`model.py` 增 `FrozenEvent`、`frozen_events[]` 与 `RULE:FROZEN_EVENT_V1`；`validate(frozen_events=...)` 比对 `version + sha256`，不匹配抛 `FROZEN_EVENT_MISMATCH` 并列出事件已知版本，无事件资料标 `UNVERIFIED`（`status=UNVERIFIED`）；`cli.py` 增 `--frozen-events`；场景 3 证据附 `00-frozen-events.json` | `pytest -q ...::test_r03_02_frozen_version_and_digest_event_verification` 与 `::test_legacy_frozen_snapshot_readable_after_unlock_and_edit`；`python -B -m crf.contracts validate ... --frozen-events tasks/03/evidence/scenarios/scenario-03-legacy-frozen/00-frozen-events.json`（见 `logs/cli.log` §R03-02） | 测试 2 passed；`version=999999` 与伪造摘要均被 `FROZEN_EVENT_MISMATCH` 拒绝并定位 `frozen_ref.version`；无事件资料 `frozen_event_verification=UNVERIFIED`、不宣称 `PASS`；可信事件源下 `VERIFIED`。`evidence/rejections.json`、`scenarios/scenario-03-legacy-frozen/00-frozen-events.json`、`03-validation.json`、`logs/cli.log` |
| **R03-03 中 T2**：重复第一条 `PRIMARY` 关联被接受，来源集合去重掩盖重复 | `2aeeccb`：`validate.py` 检查 `link_id` 与业务组合 `(dp_id, scene_id, source_id, role)` 唯一性，重复抛 `DUPLICATE_LINK`（含 `link_id` 与业务元组定位），保留不同 `role`/`source_id`/`scene_id` 的合法多对多 | `pytest -q ...::test_r03_03_duplicate_link_rejected_while_many_to_many_preserved`；`python -B -m crf.contracts validate .tmp/cli/r03-03-duplicate.json`（见 `logs/cli.log` §R03-03） | 测试 1 passed；同 `link_id` 与伪造新 `link_id` 但同业务组合均被 `DUPLICATE_LINK` 拒绝；三场景合法多对多仍 `PASS`，来源集合 0 增 0 丢。`evidence/rejections.json`、`evidence/logs/cli.log` |

**审核脚本 `probe03.py` 原样复跑**（复制审核中心脚本至整改后快照根目录执行，日志 `evidence/logs/probe03-rerun.log`）：

|脚本用例|上轮 `probe03.log`|整改后 `probe03-rerun.log`|
|---|---|---|
|`version`|`accepted`（缺陷）|`ContractError FROZEN_EVENT_MISMATCH: frozen_ref.version=999999 ... 事件已知版本=[1]`|
|`duplicate`|`accepted`（缺陷）|`ContractError DUPLICATE_LINK: link.LK_... link_id 重复; 业务关联 (...) 重复`|
|`decision`|`accepted` 但 `decision exported None` → 回读报错|`accepted`，`decision exported` 完整含 `status/actor/reason/basis/rule_ref`，回读通过|
|`missing_scene`（对照例）|`DANGLING_REFERENCE`|`DANGLING_REFERENCE`（保持拦截）|

**全量回归**：`PYTHONPATH=clinical-crf-to-cdisc ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp=<全新空目录>` → **71 passed in 13.17s**（`-v` 日志 71 passed in 12.25s）；`python -B tasks/03/evidence/tools/make_evidence.py` 重生成三场景来源集合均 `equal=true`，10 个反例全部按预期拦截。证据见 `evidence/logs/pytest.log`、`evidence/logs/cli.log`、`evidence/summary.json`。

## 8. R03-02 复审整改记录（`898e435`）

**审核来源**：`codex/task-hub` `3ea7157a16ccfb92eae953020aced6bf274a9dbc` → `REVIEWS.md`（对 `d27fa79`：**R03-01、R03-03 关闭**，R03-02 部分修复仍阻断，未签收）、`tasks/03/REVIEW.md`、`probe03.py`、`probe03.log`、`regression.log`。按 `AGENTS.md` 同时核对上游 `tasks/01/REVIEW.md`、`tasks/02/REVIEW.md`，Room01 仍待独立签收，依赖状态维持「待验证」。**仅整改 R03-02 剩余阻断，未重做已关闭两项，未修改审核结论或代签。**

**整改要点（产品提交 `898e435`）**：

|层|判定规则|报告字段|
|---|---|---|
|内部一致性（`frozen_events[]` 内嵌副本）|仅检验 `frozen_ref.version + sha256` 是否与内嵌副本自洽；矛盾抛 `FROZEN_EVENT_MISMATCH` 并标注「内部矛盾」；**永不产生 `VERIFIED`**，即使同步改写引用与内嵌版本|`frozen_event_internal_consistency = MATCH/MISMATCH/ABSENT`|
|独立核验（`frozen_events=` API 参数 / CLI `--frozen-events` / `events.frozen_events_from_db`）|仅当独立提供的 FREEZE 行匹配 `version + sha256`（且 `study` 不冲突）才标 `VERIFIED`；外部冲突抛 `FROZEN_EVENT_MISMATCH`；无独立依据保持 `UNVERIFIED`|`frozen_event_verification = VERIFIED/UNVERIFIED`、`frozen_event_source = INDEPENDENT/NONE`、`status = PASS/UNVERIFIED`|

同步改动：`model.py`（`FrozenEvent.study` 可选、`NULL_SEMANTICS` 与 `RULE:FROZEN_EVENT_V1` 语义）、`validate.py`（两层核验与报告字段）、`cli.py`（`--frozen-events` 独立语义 + `--require-verified` 严格模式，无独立依据返回 1）、`CONTRACT.md` §4/§5、证据生成脚本与测试。

**补充回归用例与命令**（均在 `clinical-crf-to-cdisc/tests/test_room03_contracts.py::test_r03_02_frozen_version_and_digest_event_verification`）：

|场景|命令|实测|
|---|---|---|
|API 同步改写|`pytest -q ...::test_r03_02_frozen_version_and_digest_event_verification`|同步改写 `frozen_ref.version` 与 `frozen_events[0].version=999999` 后默认 `validate(d)` → `UNVERIFIED`（`internal_consistency=MATCH`），不再 `PASS/VERIFIED`|
|外部冲突|同上 + `validate(paired, frozen_events=original_events)`|`FROZEN_EVENT_MISMATCH`（定位 `999999`、外部事件版本 `[1]`）|
|独立匹配|同上 + `validate(doc, frozen_events=original_events)`|`VERIFIED` / `PASS` / `source=INDEPENDENT`|
|无外部资料|同上 + `validate(doc)` 与 `validate(doc, frozen_events=[])`|均 `UNVERIFIED` / `status=UNVERIFIED`；跨研究外部事件（`study="OTHER"`）报 `FROZEN_EVENT_MISMATCH`|
|CLI 同步|`cli.main(["validate", ..., "--require-verified"])` / `"--frozen-events" ...`|无外部 `--require-verified` 返回 1；独立匹配 `--require-verified` 返回 0 且 `PASS`；同步改写默认 `UNVERIFIED`，叠加 `--frozen-events` 返回 1|

**审核脚本 `probe03.py` 复审原样复跑**（审核中心 `tasks/03/probe03.py`，日志 `evidence/logs/probe03-rerun.log`）：

|用例|上轮 `probe03.log`|本轮复跑|
|---|---|---|
|`version` / `duplicate` / `decision` / `missing_scene`|已关闭项，均预期|`FROZEN_EVENT_MISMATCH`（内部矛盾） / `DUPLICATE_LINK` / `decision` 完整导出并回读通过 / `DANGLING_REFERENCE`|
|`empty`|`UNVERIFIED`|`UNVERIFIED`|
|`external`|`PASS`|`PASS`|
|`changed pair embedded`|`PASS`（缺陷）|**`UNVERIFIED`**（不再自证）|
|`external mismatch`|`FROZEN_EVENT_MISMATCH`|`FROZEN_EVENT_MISMATCH`|
|`other study`|`ValidationError`|`ContractError`（`FROZEN_EVENT_MISMATCH`，跨研究外部事件明确拒绝）|

**全量回归与证据**：`python -B -m pytest -q -p no:cacheprovider --basetemp=<全新空目录>` → **71 passed in 12.90s**（`-v` 日志 71 passed in 12.37s）；`python -B tasks/03/evidence/tools/make_evidence.py` 三场景来源集合均 `equal=true`，11 个反例全部拦截；`evidence/r03_02_independent_check.json` 记录四组对照报告；`evidence/logs/cli.log` 末尾追加 CLI 同步语义复现。
