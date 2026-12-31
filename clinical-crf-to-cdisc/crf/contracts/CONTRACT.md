# Room 03 · 统一数据点与来源契约（`registry-contract/2.0`）

本契约是 Phase 1 快照（`crf.workflow.snapshot` / `crf.freeze.read` / `Registry.json`）的**无损 JSON 规范化层**，
不修改 `crf/schema.sql`、不改动既有公共函数签名、不把草稿标成可申报。
规则依据、空值语义与冻结版本引用遵循 `STUDY_WORKFLOW.md`、`UAT-01/AUTO_REVIEW.md` 和 `tasks/03/README.md`。

## 1. 实体关系（03-A）

```mermaid
erDiagram
    STUDY ||--o{ BATCH : "study+batch 唯一"
    BATCH ||--o| FROZEN_REF : "version + sha256"
    BATCH ||--o{ LOGICAL_POINT : "dp_id (PK)"
    BATCH ||--o{ ACQUISITION_SCENE : "scene_id (PK)"
    BATCH ||--o{ SOURCE_ATOM : "source_id (PK) / location (UK)"
    LOGICAL_POINT ||--o{ SOURCE_LINK : "dp_id (FK)"
    ACQUISITION_SCENE ||--o{ SOURCE_LINK : "scene_id (FK)"
    SOURCE_ATOM ||--o{ SOURCE_LINK : "source_id (FK)"
    LOGICAL_POINT ||--o{ MAPPING : "dp_id + STANDARD + VERSION"
    LOGICAL_POINT ||--o{ SUBMISSION_DECISION : "人工判定依据"
    LOGICAL_POINT ||--o{ REVIEW_HISTORY : "dp_id + revision"
    SOURCE_ATOM ||--o{ SOURCE_ATOM : "linked_locations"

    STUDY {
        string study PK
    }
    BATCH {
        string batch PK "sha256(study, manifest, workflow-1)"
        string contract_version "registry-contract/2.0"
        string scope "PHASE1_REVIEW_ONLY"
    }
    LOGICAL_POINT {
        string dp_id PK "规范数据点 ID"
        string canonical_dp_id FK "归并目标，等于 dp_id"
        string field
        string response_type
        string submission_status "UNASSESSED|SUBMITTED|NOT_SUBMITTED"
        string review_status "PENDING|REVIEWED|LINK:dp_id"
        int revision
        list source_dp_ids "provisional 来源 ID 集合"
    }
    ACQUISITION_SCENE {
        string scene_id PK
        string visit
        string form_id
        string section_id
        string repeat_group_id
        string record_index
        string scene_key "visit|form_id|section_id|repeat|record"
    }
    SOURCE_ATOM {
        string source_id PK
        string location UK "doc_id#xpath"
        string document FK "来源清单 doc_id"
        string source_file
        string sha256 "源 DOCX 指纹"
        string xpath "文档内 XPath"
        int page "估计页码，1-based，可空"
    }
    SOURCE_LINK {
        string link_id PK "dp_id+scene_id+source_id+role"
        string dp_id FK
        string scene_id FK
        string source_id FK
        string source_dp_id "归并前 SOURCE_DP_ID"
        string role "PRIMARY|LABEL|HEADER|INSTRUCTION|PARENT|LINKED"
        string rule_ref FK "关联依据规则 ID"
    }
    FROZEN_REF {
        string study FK
        string batch FK
        int version PK "registry_event.version"
        string sha256 "冻结 JSON 的 SHA-256"
        string action "FREEZE"
    }
    FROZEN_EVENT {
        int version PK "registry_event.version"
        string sha256 "冻结 JSON 的 SHA-256"
        string action "FREEZE"
        string actor
        string reason
    }
    FROZEN_REF ||--|| FROZEN_EVENT : "version + sha256 精确匹配"
```

**多对多语义**：`SOURCE_LINK` 为三元关联表。一个逻辑点可跨多个采集场景（如基线/访视 2 的同一体重），
一个采集场景可由多个来源构成（主提示块 + 标签/表头/条件/选项块），同一来源也可被多个点或场景引用。
归并只改变 `source_ids` 与 `canonical_dp_id`，**不删除任何 `SOURCE_ATOM` 或 `PRIMARY` link**。

## 2. 主外键与确定性键

|实体|主键|外键 / 引用|生成规则|
|---|---|---|---|
|`BATCH`|`(study, batch)`|—|`batch = workflow.snapshot()["batch"]`|
|`LOGICAL_POINT`|`dp_id`|`canonical_dp_id → points`, `review_status[LINK:] → points`, `submission_decision.rule_ref → rules`|沿用 Phase 1 `DP_` 标识，不重算|
|`ACQUISITION_SCENE`|`scene_id`|`study → batch.study`|`SC_ + sha256(version, study, visit, form_id, section_id, repeat_group_id, record_index)[:20]`|
|`SOURCE_ATOM`|`source_id`；`location` 唯一|`document/sha256/source_file → sources[] 清单`；`linked_locations → sources.location`|`SRC_ + sha256(version, study, location)[:20]`|
|`SOURCE_LINK`|`link_id`（唯一）；`(dp_id, scene_id, source_id, role)` 唯一|`dp_id → points`, `scene_id → scenes`, `source_id → sources`, `rule_ref → rules`|`LK_ + sha256(dp_id, scene_id, source_id, role)[:20]`|
|`FROZEN_REF`|`(study, batch, version)`|`study/batch → BATCH`；`(version, sha256) → FROZEN_EVENT`|由 `registry_event` 的 `FREEZE` 行提供，`sha256` 与冻结 payload 一致|
|`FROZEN_EVENT`|`version`|来自 append-only `crf.freeze.events(db, sid)` 的 `FREEZE` 行|由 `crf.contracts.events.frozen_events_from_db` 导出或 `--frozen-events` 提供|
|`MAPPING`|`dp_id + STANDARD + VERSION + VARIABLE`|`VERSION == versions[STANDARD]`，`MAPPING_RATIONALE` 必填|沿用 `crf.models.Mapping`|

悬空引用（任一外键、上下文 `_LOCATION`、`block.linked`、规则 ID、冻结指纹格式不合法）由
`validate()` 抛出 `ContractError(code="DANGLING_REFERENCE")`，并列出全部明细；**不静默跳过**。
重复的 `link_id` 或业务关联组合抛 `DUPLICATE_LINK`（保留不同 `role`/`source_id`/`scene_id` 的合法多对多）；
冻结版本与摘要不匹配抛 `FROZEN_EVENT_MISMATCH` 并定位 `frozen_ref.version` / `sha256`。

## 3. 坐标系（页面与原文追溯）

|层级|字段|含义|
|---|---|---|
|文档层|`document` (`D...`), `source_file`, `sha256`|批次内不可变原件清单；重排文件不改变 `batch`|
|结构层|`xpath`（如 `/w:document/w:body/w:p[3]`）|`word/document.xml` 无损路径，主键组成部分|
|全局定位|`location = document + "#" + xpath`|跨文档唯一来源地址；`SOURCE_XPATH` 为其 `#` 后部分|
|页面估计|`page`（1-based）、`page_estimated=true`|依据 `w:lastRenderedPageBreak` / `w:br` / `pageBreakBefore` 估计；**仅作定位参考，不作键**|
|表格坐标|`table`, `row` (`SOURCE_ROW`), `column` (`SOURCE_COLUMN`)|从 `/w:tr[n]/w:tc[m]` 与布局上下文提取；跨页表格按文档内表格序号追踪|
|关联块|`linked_locations` / `LABEL_LOCATION` / `HEADER_LOCATION` / `INSTRUCTION_LOCATION` / `PARENT_LOCATION`|同一场景的辅助来源，按 `role` 建 link|

## 4. 空值语义与提交状态

见 `NULL_SEMANTICS`（随契约 JSON 输出，便于下游独立核对）：

- **`mappings = []` 默认 `SUBMISSION_STATUS = "UNASSESSED"`（空映射仍待判）**。空映射、相似度高或缺少资料
  都**不得**自动推断 `NOT_SUBMITTED`；`validate()` 对缺少人工依据的状态直接报 `EMPTY_MAPPING_NOT_SUBMITTED`。
  空映射也不能标记为 `SUBMITTED`。
- `NOT_SUBMITTED`（含空映射情形）与 `SUBMITTED` 必须附带
  `submission_decision{status, actor, reason, basis, rule_ref}` 且 `actor`、`reason` 非空；
  域选择、非标准映射、衍生与不提交均属人工决策。该决策随 `to_snapshot` 完整导出并在
  `from_snapshot` 回读；旧快照缺失 `submission_decision` 时按 `None` 读入，仍受上述规则约束。
- `UNIT = ""` 表示单位未明确，`RESPONSE_OPTIONS = []` 表示选项未明确，均需人工修订/暂缓，不作猜填。
- `SOURCE_PAGE = null` 表示页码估计不可用，不用 0 替代。
- `frozen_ref = null` 表示活动工作快照；冻结后下游输出必须记录冻结版本与指纹。

## 5. 规则依据与冻结版本引用

- `rules[]` 登记规则版本、实现模块、规范依据与证据字段；核心采集自动通过规则为
  `SYSTEM:CRF_RULES_V1`（`crf/auto_review.py` + `crf/triage.py`，依据 `STUDY_WORKFLOW.md`、`UAT-01/AUTO_REVIEW.md`）。
  自动通过的历史由 `review_history.actor == "SYSTEM:CRF_RULES_V1"` 识别，与人工审核共同存储为 `REVIEWED`。
- 每条 `SOURCE_LINK.rule_ref` 指向 `rules[].rule_id`，保证来源/场景关联可解释、可校验。
- `frozen_ref{study, batch, version, sha256, action="FREEZE", actor, reason, created}` 对应
  `crf.freeze.read(db, sid, version)`；读取时校验 payload 的 SHA-256。冻结只表示采集版本留存，
  不表示批准申报或临床验证；标准资料版本由 `versions` 与 `standards` 单独登记。
- **冻结事件核验（`RULE:FROZEN_EVENT_V1`）** 分为两层，严格区分“内部一致”与“独立核验”：
  1. **内部一致性**：契约内嵌 `frozen_events[]` 只是同文件内的事件副本，只能检查
     `frozen_ref` 与副本是否自洽；`version` 或 `sha256` 矛盾抛 `FROZEN_EVENT_MISMATCH`
     （报告 `frozen_event_internal_consistency="MISMATCH"`）。**内嵌记录永不产生 `VERIFIED`**，
     即使把 `frozen_ref.version` 与内嵌事件版本同步改写，默认 `validate(d)` 仍为
     `frozen_event_verification="UNVERIFIED"`、`status="UNVERIFIED"`。
  2. **独立核验**：只有来自 append-only `registry_event` 的 `FREEZE` 行、经可信登记库
     `crf.contracts.events.frozen_events_from_db(db, sid)` 导出或单独提供的事件文件
     （`validate(..., frozen_events=...)` / CLI `--frozen-events <events.json>`）同时匹配
     `version + sha256` 时才标记 `VERIFIED`、`status="PASS"`（`frozen_event_source="INDEPENDENT"`）；
     外部冲突抛 `FROZEN_EVENT_MISMATCH`，无外部资料保持 `UNVERIFIED`。CLI 另提供
     `--require-verified`，使 `UNVERIFIED` 返回非 0，便于流水线强制独立核验。
  `to_snapshot` 回导 v1 快照不含事件清单，重新读入时用 `--frozen-events` 重新附加。

## 6. 输入输出样例与复现

最小样例（合成）：一份 DOCX 含「访视1 / 访视2」各一条「体重：___ kg」与一条带链接选项的
「是否合并用药？□是 □否」。经 `workflow.intake` → `workflow.snapshot` 得到 v1 JSON，再执行：

```powershell
.\.venv\Scripts\python.exe -B -m crf.contracts migrate  01-before.json 02-after.json --frozen-events 00-frozen-events.json
.\.venv\Scripts\python.exe -B -m crf.contracts export   02-after.json  03-roundtrip.json
.\.venv\Scripts\python.exe -B -m crf.contracts validate 02-after.json --frozen-events 00-frozen-events.json
.\.venv\Scripts\python.exe -B -m crf.contracts diff     01-before.json 02-after.json
```

`migrate`/`export` 均执行来源集合与 PRIMARY 来源集合**完全相等**检查（`diff_sources`），
差异明细与完整实测见 `tasks/03/evidence/`。
