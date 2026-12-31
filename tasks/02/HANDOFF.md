# Room 02 交接说明（HANDOFF）

| 项目 | 内容 |
|---|---|
| 房间 | 02 · 中文业务问题审核界面 |
| 分支 | `room/02-review-ui`（独立克隆工作目录 `room2/`，未改 `main`、任务中心及其他房间） |
| 开发基线 SHA | `6cddcb854058ef92cf224d55caa0496d2f81fc27`（= `origin/room/02-review-ui` 快照，提交信息“Room 02 中文业务问题审核界面”） |
| 依赖房间 SHA | Room 01 `room/01-baseline` 上游提交 `088d1e2`（仅改 README/tasks；**未提供 HANDOFF/REVIEW 签收证明 → 依赖状态：待验证/待复核**，见 §3） |
| 产品提交 SHA | `af56796c9477ad7af06b0e4e41ab4725479b9f59`（`Room 02：中文业务问题审核卡片与入口适配`，7 个文件，+1258/-27） |
| 文档与证据提交 | 紧随其后的本分支提交（`tasks/02/HANDOFF.md` 与 `tasks/02/evidence/`，含截图/状态/日志/合成输入/驱动脚本） |
| **R02-01 修复提交** | **本文件所在提交**（`修复 R02-01：merge_group 多记录归并原子性`）：`ui/questions/actions.py`、`crf/workflow.py`（等价内部重构）、`tests/test_room02_questions.py`（+3 用例）、`HANDOFF.md` 与 `logs/r02-01-*.log`；详见 §12 |
| 复核状态 | **待独立复核 / 待复审**。本文件所有“审核结论及缺陷号”列统一留“待审”，`REVIEW.md` 未创建、留给独立复核人填写。 |

---

## 1. 摘要

- **02-A 已完成**：新增 `ui/questions/`（纯函数卡片层 `cards.py`、动作适配层 `actions.py`、中文渲染层 `render.py`），
  在 `exceptions_app.py` 待审区渲染三类业务问题卡片：**同名判断 / 单位缺失 / 选项不明**。每张卡片展示文件、访视、
  原文、疑问、建议与可选动作；体重同名时并排展示两侧单位、上下文与原文，询问是否同一采集概念，提供
  **归并（须明确保留项并填写依据）/ 逐条独立 / 暂缓**；类型/单位/选项冲突时说明原因并**不提供归并**；
  合成例「体重 ___」「是否用药 □是 □」只允许**人工修订或暂缓，禁止猜填**（空单位、未选类型、少于两个选项、
  重复选项、缺审核人/依据均被阻止且不写库）；技术标识默认隐藏，勾选“显示技术标识（追溯用）”后才展开
  DP_ID / 来源数据点 / SOURCE_XPATH / 定位，隐藏时仍能完成全部操作。
- **02-B 已完成（真实浏览器实测）**：用 Chrome 159 headless（CDP）驱动本机 Streamlit 8512，按任务书工作顺序
  逐项走查 UAT-01 与合成例，**32 个步骤全部通过**（每个场景独立新研究号）：初始 2/2/0 → 合并 1/2/0 → 确认保留项
  0/2/1 → 独立 1/2/1 → 0/2/2 → 暂缓后两次整页刷新仍 2/2/0 且历史不增 → 合成例修订/确认 2/0/0 → 1/0/1 →
  0/0/2 → 三类冲突 2/0/0 阻止归并 → 回归冻结 V1 / 解锁 / 身高修订重待审 1/1/2 → 确认 0/1/3 → 再冻结 V2。
- **02-C 已完成**：`.\phase1.ps1 test` → **62 passed in 26.13s**（原 49 + 新增 `tests/test_room02_questions.py` 13 个用例；为 `af56796` 时点结果）。
- **R02-01 已修复（待复审）**：独立审核发现 `merge_group`（`ui/questions/actions.py`）多记录归并逐条调用 `decide`、各占独立事务，中途失败会留下部分归并。已改为**整组预校验 + 单事务写入 + 异常整组回滚**，并新增 3 条三条记录回归用例（成功 / 预校验失败 / 写库中途失败回滚）；`.\phase1.ps1 test` → **65 passed in 28.00s**。详见 §12。
- 所有改动仅限 `ui/questions`、`exceptions_app.py` 入口适配、本任务专属测试与 `tasks/02/` 证据文档；
  `crf/workflow.py` 仅为 R02-01 做了**等价的内部重构**（抽出 `_validate_distinct` / `_decide_in_tx` 供事务内复用，`decide` 对外行为与错误文案不变）；**未改** `crf/*` 的判定规则、追溯、冻结、`storage`、`auto_review` 状态机、`exceptions.ps1`/`phase1.ps1`、数据库结构，
  未新增数据表，未提交数据库或任何真实数据。

## 2. 环境、版本与工具文档

| 项目 | 实测值 / 说明 | 证据 |
|---|---|---|
| 操作系统 / Python | Windows-10-10.0.17763-SP0 / Python 3.13.14（venv `.venv`，独立克隆内） | `evidence/logs/env.txt` |
| 关键依赖 | streamlit 1.69.0、pytest 8.4.2、python-docx 1.2.0、pydantic 2.12.5、pandas 2.3.3、openpyxl 3.1.5、lxml 6.0.2、PyMuPDF 1.27.2.3、altair 6.4.0、pyarrow 26.0.1、numpy 2.6.0、protobuf 7.37.1、pillow 13.0.0、websockets 17.4 | `evidence/logs/env.txt` |
| 依赖准备方式 | 按 `requirements-phase1.txt` 解析并离线安装：工作区 `_wheels/`（49 个 wheel，`resolved.json` 记录来源），`pip install --no-index --find-links _wheels -r requirements-phase1.txt`（直连 pypi 在本机极慢、清华镜像 pip 403，改用 `curl` 下载 wheel） | 工作区 `_wheels/`（未入库） |
| 浏览器（真实界面） | Chrome 159.0.8154.113 headless，`--remote-debugging-port=9223`，CDP Protocol 1.3 | `evidence/logs/env.txt`、`evidence/tools/README.md` |
| 测试工具文档 | Streamlit **App Testing**（`AppTest.from_file`、`.run()`、`widget.set_value`、`.click()`、`file_uploader.upload`），实际采用版本 **1.69.0**，访问日期 **2026-12-31**，<https://docs.streamlit.io/develop/api-reference/app-testing>；`pytest` 文档（fixtures、`tmp_path`、`monkeypatch`、`pytest.raises`），实际采用版本 **8.4.2**，访问日期 **2026-12-31**，<https://docs.pytest.org/en/stable/> | 本文件 |

## 3. 依赖与基线 SHA

| 依赖项 | SHA | 签收状态 | 说明 |
|---|---|---|---|
| 本房间基线 `room/02-review-ui` | `6cddcb854058ef92cf224d55caa0496d2f81fc27` | 本次开发基线（= `origin/room/02-review-ui` 当前快照） | `git -C room2 rev-parse @{u}` 与本地基线一致 |
| 上游 Room 01 `room/01-baseline` | `088d1e2`（任务书/任务中心登记的上游提交） | **未提供 HANDOFF/REVIEW 签收证明（任务书明确“此次包未提供签收证明”）→ 待验证/待复核** | Phase 1 产品代码已包含在 02-review-ui 基线快照中；本房间未从 Room 01 引入任何额外产品提交，也未改动其文件 |
| 任务中心 `codex/task-hub` | 参考克隆 `repo-hub` HEAD `5e8263be69beff98760fb72cdbe9e5623ff68b09` | 只读参考，未修改 | 仅用于阅读 `README.md`、`ROOM02_DISPATCH.md`、`tasks/02/README.md` |
| `main` | `7b60e10`（任务书登记） | **未触碰、未修改** | 本房间交付仅停留在 `room/02-review-ui` 分支 |

## 4. 已做 / 未做

**已做**

1. 阅读 `README.md`（任务中心）、`ROOM02_DISPATCH.md`（外部 AI 任务书 v1）、`tasks/02/README.md`、`PLAN.md`、
   `STUDY_WORKFLOW.md`、`UAT-01/AUTO_REVIEW.md`、`UAT-01/UAT.csv`，核对来源、归并、历史与冻结约束。
2. 02-A：`ui/questions/cards.py`（纯函数、可 JSON 序列化）、`ui/questions/actions.py`（复用 `decide`/`edit`，
   不新增表）、`ui/questions/render.py`（Streamlit 中文卡片）、`exceptions_app.py` 入口改造。
3. 02-B：真实浏览器按“初始 / 合并 / 独立 / 暂缓（刷新两次）/ 回归（冻结、解锁、身高修订）/ 合成例 / 三类冲突”
   逐路径实测，留存 32 张截图、32 份状态 JSON 与汇总状态表、运行日志。
4. 02-C：新增 `clinical-crf-to-cdisc/tests/test_room02_questions.py`（13 个用例）；`.\phase1.ps1 test` 62 passed。

**未做 / 待验证（如实标注）**

| 项 | 状态 | 说明 |
|---|---|---|
| Room 01 依赖签收核对 | **待验证** | 未取得 Room 01 `HANDOFF.md`/`REVIEW.md` 签收证明；本房间未宣称“依赖已验收” |
| `.\exceptions.ps1`（ui 模式，默认 8502 端口）直接运行 | **环境差异，待复核确认** | 本机 8502 被另一工作区进程（PID 17952，非本房间）占用，为避免干扰未停用；改用**相同参数**在 127.0.0.1:8512 启动同一 `exceptions_app.py`（命令见 `evidence/tools/README.md`）。`exceptions.ps1`/`phase1.ps1` 本身未修改 |
| 合成例“规则未收录单位”（如 `斤`）在真实界面中的继续修订/确认 | **部分待验证** | AppTest 与纯函数用例 `test_revised_unlisted_unit_can_be_confirmed_or_revised_again` 已覆盖（修订后仍可继续修订/确认/暂缓），真实浏览器只截图了 `kg` 路径（`13-unit-revised-pending.png`） |
| 归并后的“解除归并”界面路径（`study_review.py` 既有能力） | **未在本次真实界面截图**（沿用既有界面，未改动） | 由既有测试与未修改的 `crf.workflow.unlink` 覆盖；如需补充截图请复核人指示 |
| 真实项目数据 / 真实标准正文 | **未使用（按任务边界）** | 仅 UAT-01 公开样例与合成 DOCX |

## 5. 变更文件清单

**产品提交 `af56796`（产品改动与测试）**

| 文件 | 性质 | 说明 |
|---|---|---|
| `ui/__init__.py`、`ui/questions/__init__.py` | 新增 | 导出 `build_card, build_side, conflict_reasons, original_text, pending_cards, render_card` |
| `ui/questions/cards.py` | 新增 | 纯函数卡片层：卡片契约、`side_status`（待审/暂缓待审/修订待审/归并后待审/规则通过/人工已审/已归并至其他数据点）、`option_issue`、`conflict_reasons`、`revise_kind_for`、`pending_cards` |
| `ui/questions/actions.py` | 新增 | 入口适配：`confirm_independent`（`decide(p,p)`）、`defer`（`edit(..., "暂缓："+原因, REVIEW_STATUS="PENDING")`）、`revise_definition`（人工填写单位或类型+选项，校验非空/≥2 项/不重复）、`merge_group`（~~逐从属校验三元组一致后 `decide`~~ → R02-01 修复后：整组预校验 + 单事务原子归并，见 §12） |
| `ui/questions/render.py` | 新增 | Streamlit 中文卡片：并排原文对照、归并保留项 radio+审核人/依据、修订单位/选项表单、独立确认、暂缓；`show_tech` 时在 expander 展示技术标识 |
| `exceptions_app.py` | 修改（+13/-27） | 待审区改为问题卡片（`pending_cards` + `selectbox("待审问题")` + `checkbox("显示技术标识（追溯用）")` + `render_card`）；移除旧“待审例外”下拉与 `manual-` 表单；保留指标行、`查看全部记录、修订或解除归并` 视图、拆分面板、标准登记、Excel、批次 QC、版本面板；`intake` 导入保持不变 |
| `clinical-crf-to-cdisc/tests/test_room02_questions.py` | 新增 | 13 个用例（详见 §8 02-C 行） |

**文档与证据提交（`tasks/02/`，本文件所在提交）**

- `tasks/02/HANDOFF.md`（本文件）
- `tasks/02/evidence/screenshots/*.png`（32 张，1440×1000 视口全页截图）
- `tasks/02/evidence/state/*.json`（32 份逐步状态导出）+ `state/STATE_TABLE.md`（32 步状态表）
- `tasks/02/evidence/logs/phase1-test.log`（`phase1.ps1 test` 原始输出）、`logs/real-ui-run.log`（真实界面运行日志）、`logs/env.txt`
- `tasks/02/evidence/synthetic/`（`make_synthetic.py`、7 个合成 DOCX、`README.md`）
- `tasks/02/evidence/tools/`（`run_real_ui_evidence.py`、`cdp_driver.py`、`README.md`，证据驱动脚本存档）

**R02-01 修复提交（本文件所在提交）**

| 文件 | 性质 | 说明 |
|---|---|---|
| `ui/questions/actions.py` | 修改 | `merge_group` 重写：同一 `BEGIN IMMEDIATE` 事务内先对保留项与全部被归并项做整组预校验（存在性、是否已归并、从属来源、类型/选项/单位三元组），全部通过后再逐条写入；任何校验失败或写库异常由 `with db:` 整体回滚。对外签名 `(db, sid, retained_id, alias_ids, actor, reason)` 不变 |
| `crf/workflow.py` | 修改（等价重构） | 从 `decide` 抽出只读校验 `_validate_distinct(r, p, target)` 与事务内判定 `_decide_in_tx(db, sid, r, p, target, actor, reason)`；`_record` 返回更新后的 `Point`。`decide` 仍自带事务、先校验 `p != point` 再复用 `_decide_in_tx`，对外行为、错误文案、历史写入顺序完全不变 |
| `clinical-crf-to-cdisc/tests/test_room02_questions.py` | 修改（+3 用例） | 新增 R02-01 三条记录回归：`test_merge_group_three_records_atomic_success`、`test_merge_group_three_records_precheck_failure_changes_nothing`、`test_merge_group_three_records_db_failure_rolls_back_all_writes` |
| `tasks/02/evidence/logs/r02-01-phase1-test.log` | 新增 | 修复后 `phase1.ps1 test` 原始输出：`65 passed in 28.00s` |
| `tasks/02/evidence/logs/r02-01-red-before-fix.log` | 新增 | 同一批新用例运行在修复前代码（`93b964a`）上的输出：`2 failed, 1 passed`（两条失败用例复现“部分归并残留”），证明回归用例可捕获 R02-01 |
| `tasks/02/HANDOFF.md` | 修改 | 增加 R02-01 缺陷说明、修复方案、红绿验证与复审指引（§12） |

> 说明：`.gitignore` 含 `*.doc*`、`*.log`，故 `evidence/synthetic/*.docx` 与 `evidence/logs/*.log` 通过 `git add -f` 纳入；
> 运行产物 `study-review.sqlite`、`.venv/`、`.deps/`、`.tmp/` 未提交。

## 6. 新增公共接口与输入输出示例（提请评审）

`ui/questions` 为新增包（任务书建议修改范围“ui/questions、入口适配”），未改动 `crf` 既有公共接口。
R02-01 修复仅在 `crf.workflow` 新增**私有**复用函数 `_validate_distinct`、`_decide_in_tx`（`_record` 由返回 `None` 改为返回更新后的 `Point`，既有调用方均未使用其返回值），无新增公共 API。请复核以下契约：

1. `cards.build_card(data, why, dp) -> dict`（纯函数，不读写数据库）——输入 `snapshot/screen` 快照与 `triage.reasons`，输出卡片字典，
   键：`dp_id, kind, kind_label, field, label, status, question, suggestion, reasons, reasons_label, actions, action_labels, sides, current, point, group, conflicts, merge_blocked, merge_block_reason, revise_kind`。
   示例（UAT-01 初始，`test_card_contract_example_is_json_serialisable` 校验可 JSON 序列化）：

   ```json
   {"dp_id": "DP_…", "kind": "same_name", "kind_label": "同名判断", "field": "体重",
    "label": "同名判断｜体重｜B-Visit.docx（1 次采集）", "status": "待审",
    "question": "「体重」在 2 条记录中同名出现，它们是否同一采集概念？",
    "actions": ["merge", "independent", "defer"], "conflicts": [], "merge_blocked": false}
   ```

   冲突示例（单位不一致）：`actions` 为 `["independent","defer"]`（不含 `merge`），`merge_blocked=true`，
   `merge_block_reason="单位不一致：… 为「kg」，… 为「cm」"`。
2. `cards.pending_cards(data, why) -> list[dict]`：按队列顺序为“需人工”点生成卡片；标签使用业务语言（`类型｜字段｜文件（N 次采集）`，同标签追加 ` #n`）。
3. `cards.build_side(data, dp, blocks=None, last=None) -> dict`、`conflict_reasons(sides) -> list[str]`、`original_text(row, blocks) -> str`（展示用原文）。
4. `actions.confirm_independent(db, sid, point, actor, reason)`、`defer(...)`、`revise_definition(..., unit=None, response_type=None, response_options=None)`、`merge_group(db, sid, retained_id, alias_ids, actor, reason)`：
   - 输入示例：`revise_definition(db, sid, point, "DM-赵", "对照原件确认单位为 kg", unit="kg")`；
   - `merge_group` 示例：`actions.merge_group(db, sid, "DP_保留项", ["DP_别名1", "DP_别名2"], "DM-三例", "三份文件均为体重 kg，按同一概念归并")`；
     输出：`snapshot(db, sid)`（保留项 `PENDING`、`REVISION` 按归并条数递增，别名 `LINK:<保留项>`、`REVISION=2`，每组别名写 1 条 `LINK` 历史 + 保留项写 1 条 `PENDING` 历史）；失败抛 `ValueError` **或数据库异常**（如注入的写库失败），此时整组无任何写入/全部回滚，数据点版本、审核历史与 `registry_event` 与调用前逐行一致（`test_merge_group_three_records_*` 断言）；
   - 校验失败抛 `ValueError`（“请填写审核人和依据，二者均不得为空”“请填写修订后的单位，系统不会代为猜测”“至少填写两个选项，每行一项；系统不会猜测缺失选项”“请先解除已有归并”“该数据点已有从属来源，不能再次归并”“类型、选项或单位不同，请先核对”（与 `crf.workflow.decide` 共用同一校验与文案）等），且不写库。
5. `render.render_card(db, sid, card, show_tech=False)`：仅界面渲染；`show_tech=True` 时在 expander 展开技术标识。

## 7. 验收清单对照（`tasks/02/README.md`）

| 验收项 | 实测结论 | 证据 |
|---|---|---|
| UAT-01 两份样例仅两条体重待判断 | **通过**：初始 2/2/0，待审问题下拉恰 2 张“同名判断：体重”卡片，身高/测量日期规则通过（历史 2 条，操作人 `SYSTEM:CRF_RULES_V1`）；“查看全部记录”可见采集场景 8 行（含身高、测量日期） | `evidence/screenshots/01-init-same-name.png`、`05a-indep-before.png`、`23-regress-all-points.png`、`evidence/state/STATE_TABLE.md` |
| 暂缓仍待审 | **通过**：暂缓后仍 2/2/0，`REVIEW_STATUS=PENDING`、`REVISION=2`、历史 +1（原因 `暂缓：…`），刷新/重新导入两次仍 2/2/0 且历史不新增；冻结被待审阻止（单测） | `07b-defer-still-pending.png`、`08-refresh1-still.png`、`09-refresh2-still.png`、`state/07b…json`、`test_defer_keeps_pending_and_refresh_adds_no_history` |
| 无技术字段也能完成操作 | **通过**：默认不渲染技术标识区、页面无 `DP_`/`SOURCE_XPATH`/xpath；合并、独立、暂缓、修订全部在不含技术字段的卡片内完成；勾选开关并展开后才可见技术标识 | `01`/`03`/`04`/`06`/`10`/`13`/`17`/`27` 截图、`11-synth-show-tech.png` |

## 8. 逐例证据表（按任务书格式；审核列留“待审”）

> 复现通用步骤：独立克隆 `room2/` → 按 §2 准备 `.venv` 与依赖 → 启动 8512（`evidence/tools/README.md`）→
> 运行 `.\.venv\Scripts\python.exe -u tasks\02\evidence\tools\run_real_ui_evidence.py`（脚本每次清空运行时库，
> 研究号固定可复现）。产品 SHA 均指 `af56796c9477ad7af06b0e4e41ab4725479b9f59`；依赖 SHA 均指基线 `6cddcb8`（Room 01 上游 `088d1e2` **未签收，待验证**）。

|目标及清单项|产品 SHA / 依赖 SHA|用例与复现步骤|预期与实测|证据路径|审核结论及缺陷号|
|---|---|---|---|---|---|
|02-A 三类卡片：同名判断（并排/疑问/建议/动作/保留项与依据/阻止）|`af56796` / 基线 `6cddcb8`（Room 01 `088d1e2` 未签收）|实际界面：研究号 `UAT-R02-MERGE`，导入 `UAT-01/A-Matrix.docx` + `B-Visit.docx`。初始查看卡片；不选保留项点“确认归并（保留所选）”；选“保留项 2｜A-Matrix.docx”但不填审核人/依据再点；填审核人 `DM-张`、依据后归并；再填独立确认人/依据确认保留项。单测 `test_ui_uat01_merge_path`、`test_card_contract_example_is_json_serialisable`|预期：并排展示 A/B 单位 `kg`、访视与原文（`筛选期 · 体重（kg）：___`、`基线期 …（空白）`、`治疗结束 …`、`体重：___ kg`），疑问询问是否同一概念，建议说明归并/独立/暂缓；未选保留项提示“请先明确保留哪一条记录”，缺审核人/依据提示“请填写审核人和依据，二者均不得为空”，两次均无变更；合并后保留项 A-Matrix 回到待审（`归并后待审`，REVISION=2），B 为 `LINK:A`，4 次采集（A×3+B×1，2 个原始来源）；确认后保留项 `REVIEWED`。**实测**：指标 2/2/0 → 2/2/0 → 2/2/0 → 1/2/0 → 0/2/1，历史 2→4→5，`points=3 rows=8`，全部一致|`evidence/screenshots/01-init-same-name.png`、`02a-merge-retain-required.png`、`02b-merge-actor-required.png`、`03-merged-retained-pending.png`、`04-merge-confirmed.png`；`evidence/state/01…04*.json`|待审|
|02-A 合成例：单位缺失（提示核对单位、允许修订或暂缓、禁止猜填）|`af56796` / 基线 `6cddcb8`|实际界面：研究号 `UAT-R02-SYNTH`，导入 `evidence/synthetic/合成-缺单位与缺选项.docx`（原文 `体重 ___`）。选“单位缺失｜体重”卡片；不填单位直接点“保存修订并继续待审”；再填修订人 `DM-赵`、原因、单位 `kg` 保存；再填独立确认人/依据确认。单测 `test_missing_unit_card_revise_or_defer_no_guess`、`test_ui_synthetic_cards_hidden_tech_and_revise`、`test_revised_unlisted_unit_can_be_confirmed_or_revised_again`|预期：疑问“原文「体重 ___」是数值字段，但没有写明单位。该数值应使用什么单位？”，建议明确“系统不会猜测、推断或代填单位”，动作仅 修订/暂缓；未填单位提示“请填写修订后的单位，系统不会代为猜测”且不写库（`UNIT=""`、REVISION=1、历史 0）；人工填写 `kg` 后 `UNIT=kg`、`PENDING`、REVISION=2，历史 1 条，卡片`修订待审`，可继续确认独立（0→人工已审）或修订/暂缓。**实测**：指标 2/0/0 → 2/0/0 → 2/0/0 → 1/0/1，历史 0→1→2，一致|`evidence/screenshots/10-synth-default-hidden-tech.png`、`12-missing-unit-blocked.png`、`13-unit-revised-pending.png`、`14-synth-weight-confirmed.png`；`evidence/state/10…14*.json`；合成输入 `evidence/synthetic/合成-缺单位与缺选项.docx` + `evidence/synthetic/make_synthetic.py`|待审|
|02-A 合成例：选项不明（提示缺失选项、允许修订或暂缓、禁止猜填）|`af56796` / 基线 `6cddcb8`|实际界面：`UAT-R02-SYNTH` 选“选项不明｜是否用药”（原文 `是否用药 □是 □`）；不选响应类型直接保存；选“单选”但仅 1 项（文本域默认只有已识别的“是”）保存；文本域改为“是/否”后保存；确认独立。单测 `test_missing_options_card_revise_or_defer_no_guess`、`test_ui_synthetic_cards_hidden_tech_and_revise`|预期：疑问“原文「是否用药 □是 □」的选项不完整：第 2 个选项框为空，缺少选项文字。该问题应包含哪些选项？”，建议“系统不会猜测缺失选项”，动作仅 修订/暂缓；文本域默认值为 `是`（不预填缺失项）；未选类型提示“请选择响应类型（单选或多选）”；仅 1 项提示“至少填写两个选项”；两次均不写库（仍 `MULTIPLE`/`["是",""]`/REVISION=1）；补全后 `SINGLE`、`["是","否"]`、`PENDING`、REVISION=2、QC 不再有 `OPTIONS_INCOMPLETE`；确认后 0/0/2、历史 4。**实测**：指标 2/0/0→1/0/1（体重确认）→1/0/1→1/0/1→1/0/1→0/0/2，历史 1→2→3→4，一致|`evidence/screenshots/15-missing-options-type-required.png`、`16-missing-options-one-option-blocked.png`、`17-options-revised-pending.png`、`18-synth-all-confirmed.png`；`evidence/state/15…18*.json`|待审|
|02-A 隐藏技术标识后仍能完成操作|`af56796` / 基线 `6cddcb8`|实际界面：合成例默认状态检查页面无 `DP_`/`SOURCE_XPATH`/xpath 且不渲染“技术标识（追溯用）”区；勾选“显示技术标识（追溯用）”并展开，可见 `DP_ID：DP_…`、`来源数据点`、`SOURCE_XPATH：/w:document/…`、`文件 :: 定位`；关闭开关后再次隐藏；随后在隐藏状态下完成修订与确认（见上两行）。单测 `test_ui_synthetic_cards_hidden_tech_and_revise`|预期：默认与关闭后业务卡片仅含文件、访视、原文、疑问、建议、动作；开启后才出现技术标识；隐藏状态不影响任何操作。**实测**：默认展开区仅 `拆分一次采集`、`标准版本与来源登记`；开启后技术区可见且指标仍 2/0/0；关闭后 `DP_` 不再出现；后续修订/确认全部在隐藏状态下完成|`evidence/screenshots/10-synth-default-hidden-tech.png`、`11-synth-show-tech.png`、`13-unit-revised-pending.png`、`17-options-revised-pending.png`；`evidence/state/10…18*.json`|待审|
|02-A 冲突阻止归并（单位/类型/选项）|`af56796` / 基线 `6cddcb8`|实际界面三组：`UAT-R02-CONFLICT-UNIT`（`合成-冲突A-体重kg.docx` + `合成-冲突B-体重cm.docx`）、`UAT-R02-CONFLICT-TYPE`（`合成-冲突C-是否用药单选.docx` + `合成-冲突D-是否用药多选.docx`）、`UAT-R02-CONFLICT-OPTIONS`（`合成-冲突E-状态A.docx` + `合成-冲突F-状态B.docx`）。导入后查看卡片、按钮列表与库状态。单测 `test_conflict_blocks_merge_for_unit_type_and_options`、`test_ui_same_name_conflict_blocks_merge`|预期：卡片显示“不能归并：…”、原因含“单位不一致/类型不一致/选项不一致”（并排展示两侧单位/类型/选项），**不提供**“确认归并（保留所选）”按钮，动作仅 独立确认/暂缓；库无变更（pending=2、历史 0、全 `PENDING`）。**实测**：三组均 2/0/0、按钮中无“确认归并”、原因分别为 `单位不一致：…「kg」…「cm」`、`类型不一致：…单选…多选`、`选项不一致：…「是 / 否」…「是 / 可能」`，卡片 `merge_blocked=true`、`actions` 不含 `merge`，历史 0|`evidence/screenshots/19-conflict-unit-blocked.png`、`20-conflict-type-blocked.png`、`21-conflict-options-blocked.png`；`evidence/state/19…21*.json`；合成输入 `evidence/synthetic/`|待审|
|02-B 初始路径（UAT-01 同批导入）|`af56796` / 基线 `6cddcb8`|实际界面：新研究号 `UAT-R02-MERGE`，同批上传 `A-Matrix.docx` 与 `B-Visit.docx`，点“导入并筛选例外”。单测 `test_uat01_only_two_weight_cards_and_rule_history`|预期：2/2/0，仅两条体重待审（两张同名判断卡片），身高与测量日期规则通过，“查看全部记录”可见全部 8 行（含身高、测量日期），“历史”仅 2 条规则记录（操作人 `SYSTEM:CRF_RULES_V1`）。**实测**：2/2/0；`points=4 rows=8 history=2`，历史 actor 均为 `SYSTEM:CRF_RULES_V1`；卡片标签 `同名判断｜体重｜B-Visit.docx（1 次采集）`、`…｜A-Matrix.docx（3 次采集）`；候选 `{"体重": [2 个 DP_ID]}`|`evidence/screenshots/01-init-same-name.png`、`05a-indep-before.png`、`22-regress-both-independent.png`（前置 0/2/2）、`23-regress-all-points.png`（全量视图与历史表）；`evidence/state/01-init-same-name.json`|待审|
|02-B 合并路径|`af56796` / 基线 `6cddcb8`|`UAT-R02-MERGE`：选“保留项 2｜A-Matrix.docx”+ 审核人 `DM-张` + 依据 → 确认归并 → 核对卡片 4 次采集与来源 → 独立确认 `DM-张`。单测 `test_ui_uat01_merge_path`|预期：合并后 1/2/0，保留项回到待审，卡片展示 4 次采集与两份文件来源，确认后 0/2/1。**实测**：1/2/0（`points=3 rows=8 history=4`，体重采集 4 行=A×3+B×1、2 个 `SOURCE_DP_ID`，保留项 `PENDING/REV=2`、状态显示“归并后待审”，`source_ids` 仅 1 个非恒等映射）→ 确认后 0/2/1（`history=5`，保留项 `REVIEWED`）|`evidence/screenshots/03-merged-retained-pending.png`、`04-merge-confirmed.png`；`evidence/state/03…04*.json`|待审|
|02-B 独立路径|`af56796` / 基线 `6cddcb8`|实际界面：新研究号 `UAT-R02-INDEP`，同批导入；对默认卡片填 `DM-李`/依据确认独立；对剩余卡片（A-Matrix）再填 `DM-李`/依据确认。单测 `test_ui_uat01_independent_path`|预期：逐条确认后 0/2/2，两个体重概念与来源分别保留。**实测**：2/2/0 → 1/2/1（`history=3`，剩余 1 张卡片状态仍“待审”）→ 0/2/2（`points=4 rows=8 history=4`，两个体重点均 `REVIEWED`，`source_ids` 全部恒等，4 条体重采集 `DP_ID==SOURCE_DP_ID` 分属 2 点）|`evidence/screenshots/05a-indep-before.png`、`05b-indep-first-confirmed.png`、`06-indep-both-confirmed.png`；`evidence/state/05a…06*.json`|待审|
|02-B 暂缓路径（刷新两次）|`af56796` / 基线 `6cddcb8`|实际界面：新研究号 `UAT-R02-DEFER`，同批导入；填暂缓操作人 `DM-周`、原因 → 点“暂缓（保持待审）”；随后**整页重载 + 重新导入同一研究号同一批文件**两次。单测 `test_ui_uat01_defer_path_refresh_twice`、`test_defer_keeps_pending_and_refresh_adds_no_history`|预期：暂缓后仍 2/2/0、历史 +1（原因以“暂缓：”开头）、被暂缓点 `PENDING/REV=2`、卡片显示“暂缓待审”；刷新两次仍 2/2/0 且历史不新增。**实测**：暂缓后 2/2/0，`history=3`，末条 `暂缓：与统计部确认体重概念后再定`（`DM-周`）；刷新 1 次、2 次均 2/2/0、`history=3`、暂缓点 `PENDING/REV=2/UNIT=kg` 未改写、卡片仍“暂缓待审”|`evidence/screenshots/07a-defer-before.png`、`07b-defer-still-pending.png`、`08-refresh1-still.png`、`09-refresh2-still.png`；`evidence/state/07a…09*.json`|待审|
|02-B 回归：冻结、解锁、身高修订后重新待审、再冻结|`af56796` / 基线 `6cddcb8`|实际界面：新研究号 `UAT-R02-REGRESS`，同批导入；两条体重分别独立确认 `DM-王`（0/2/2）；勾选“查看全部记录、修订或解除归并”；版本表单填 `DM-王`、依据、勾选确认 → “冻结当前版本”；填依据 → “解锁并保留历史”；“选择数据点=身高” → 展开“修订字段或解除归并” → 字段改 `身高值`、修订人 `DM-王`、原因 → “保存并重新待审”；取消全量视图看卡片；“确认当前点独立并复核”；再次冻结。“查看全部记录”可见身高与测量日期行。单测 `test_ui_uat01_regression_freeze_unlock_edit_height`|预期：冻结 V1 成功（locked、versions=[1]），解锁保留历史（versions 仍 [1]、事件 FREEZE→UNLOCK），身高修订后 `身高值 PENDING/REV=3`、`UNIT=cm`、采集行 `SOURCE_FIELD` 仍为原文“身高”、指标 1/1/2，卡片“待确认：身高值 / 修订待审”须再次人工确认；确认后 0/1/3、`history=6`；再冻结 V2（versions=[1,2]，V1 快照保留“身高”，V2 含“身高值”）。**实测**：0/2/2 →（冻结视图不显示指标行，库 locked=True、versions=[1]、V1 `pending=0` 字段含“身高”）→ 解锁 0/2/2、locked=False、事件 FREEZE/UNLOCK → 修订后 1/1/2（`history=5`，`身高值 PENDING/REV=3/cm`，`SOURCE_FIELD=身高`）→ 卡片“待确认：身高值”修订待审 → 确认后 0/1/3（`history=6`）→ 冻结 V2（versions=[1,2]，V1 `height_fields=["身高"]`、V2 `["身高值"]`，事件 FREEZE→UNLOCK→FREEZE）|`evidence/screenshots/22-regress-both-independent.png`、`23-regress-all-points.png`、`24-regress-frozen-v1.png`、`25-regress-unlocked.png`、`26-regress-height-revised-pending.png`、`27-regress-revised-card.png`、`28-regress-height-confirmed.png`、`29-regress-frozen-v2.png`；`evidence/state/22…29*.json`|待审|
|02-C 自动化测试（三类卡片与状态变化测试）|`af56796` / 基线 `6cddcb8`；pytest 8.4.2、streamlit 1.69.0|在 `room2` 执行 `powershell -NoProfile -ExecutionPolicy Bypass -File .\phase1.ps1 test`（`PYTHONPATH` 由脚本设置；Windows 临时目录权限问题通过 `PYTEST_ADDOPTS="--basetemp=<room2>/.tmp/pytest"` 规避）。新增 `clinical-crf-to-cdisc/tests/test_room02_questions.py` 13 个用例：卡片契约与 JSON 可序列化、非标单位修订后仍可确认、UAT-01 仅两张体重卡与规则历史、合成缺单位、合成缺选项、暂缓双刷新不增历史、三类冲突阻止归并、界面合并路径、界面独立路径、界面暂缓双刷新、界面合成例与隐藏技术标识、界面冲突阻止归并、界面冻结/解锁/身高修订回归|预期：原 49 个回归用例不破坏、新增 13 个用例全过；失败项如实记录。**实测**：`62 passed in 26.13s`（无 failed、无 skipped、无 error）|`evidence/logs/phase1-test.log`；测试文件 `clinical-crf-to-cdisc/tests/test_room02_questions.py`|待审|
|02-C 环境准备与依赖（requirements-phase1.txt）|`af56796` / 基线 `6cddcb8`|独立 `.venv`（Python 3.13.14），按 `requirements-phase1.txt` 离线安装 49 个 wheel（工作区 `_wheels/`，`resolved.json` 记录解析来源与 SHA）；`pip list` 记录关键依赖版本；真实浏览器 Chrome 159 CDP 1.3|预期：依赖可离线安装、应用可启动、测试与实测可复现。**实测**：streamlit 1.69.0 / pytest 8.4.2 / python-docx 1.2.0 / pydantic 2.12.5 等安装成功；8512 健康检查 200；真实界面 32 步全部通过（`ALL STEPS PASSED: 32 steps in 180.8s`）|`evidence/logs/env.txt`、`evidence/logs/real-ui-run.log`、`evidence/tools/README.md`|待审|
|依赖核对：Room 01 前置签收|—|检查 Room 01 `room/01-baseline` 是否提供 HANDOFF/REVIEW 与已验收提交|预期：依赖有签收证明再宣称“依赖已验收”。**实测**：任务书明确“此次包未提供签收证明”，仓库 `room/01-baseline`（`088d1e2`）仅 README/tasks 变更，**缺件：Room 01 的 HANDOFF.md / REVIEW.md 签收结论** → 本行结论标“**待验证**”，未宣称依赖已通过|本文件 §3；任务书 `ROOM02_DISPATCH.md` 第 7 行|待审|
|**R02-01 修复**：三条记录归并成功（单事务原子提交）|修复提交（本文件所在提交）/ 基线 `6cddcb8`|单测 `test_merge_group_three_records_atomic_success`：`screened("MERGE3-OK", three_weight_files())` 导入三份独立访视的 `体重：___ kg` → 初始 3 点均待审、历史 0 → 取 `pending_cards` 首卡 `group`（恰 3 个 DP）→ `actions.merge_group(db, sid, retained, [alias1, alias2], "DM-三例", "三份文件均为体重 kg，按同一概念归并")`。复现：`powershell -NoProfile -ExecutionPolicy Bypass -File .\phase1.ps1 test`（或加 `-k merge_group_three`）|预期：一次调用完成两条归并；保留项 `PENDING/REVISION=3`；两别名 `LINK:保留项/REVISION=2`；`points=1`；3 条体重采集行 `DP_ID` 均为保留项、`SOURCE_DP_ID` 三个互异；`source_ids` 三项全指向保留项；历史 4 条依次为 `(alias1,2,LINK) → (保留项,2,PENDING) → (alias2,2,LINK) → (保留项,3,PENDING)`，审核人均 `DM-三例`；调用结束 `db.in_transaction=False`。**实测：通过**（修复后全量 65 passed）|`clinical-crf-to-cdisc/tests/test_room02_questions.py`；`evidence/logs/r02-01-phase1-test.log`；本文件 §12|待审|
|**R02-01 修复**：三条记录归并失败（预校验失败整组不写库）|修复提交（本文件所在提交）/ 基线 `6cddcb8`|单测 `test_merge_group_three_records_precheck_failure_changes_nothing`：三份文件 A `kg`、B `kg`、C `cm` → 保留 A，别名 `[B（合法）, C（单位冲突）]`（修复前会先提交 B 再在 C 失败）。复现同上|预期：抛 `ValueError`（“类型、选项或单位不同，请先核对”）；整组不写库。**实测：通过**——异常匹配；调用前后 `snapshot(db, sid)` 完全相等；`raw_state`（`data_point` 的 `id/revision/payload`、`review_history` 全行、`registry_event` 全行）逐行相等；`pending=3`、三点均 `PENDING/REVISION=1`、`history=0`；`db.in_transaction=False`。修复前同一用例**失败**（B 残留 `REVISION=2` 与 2 条历史），红绿证据见 `r02-01-red-before-fix.log`|同上；`evidence/logs/r02-01-red-before-fix.log`；§12|待审|
|**R02-01 修复**：三条记录写库中途失败（已写内容整体回滚）|修复提交（本文件所在提交）/ 基线 `6cddcb8`|单测 `test_merge_group_three_records_db_failure_rolls_back_all_writes`：三条 `kg`；对第二条别名 `alias2` 注入 SQLite 触发器 `BEFORE UPDATE … RAISE(ABORT,'注入失败…')`（`NEW.id=alias2 AND NEW.revision=2`）→ 调用 `merge_group(db, sid, retained, [alias1, alias2], …)` → 移除触发器后重试同一调用。复现同上|预期：第一条别名与保留项的更新已执行后，第二条写库抛 `sqlite3.IntegrityError`，整组回滚，不留半归并。**实测：通过**——异常匹配“注入失败”；调用前后 `snapshot` 与 `raw_state` 完全相等（无 `data_point` 更新、无新增 `review_history`）；`db.in_transaction=False`；`DROP TRIGGER` 后同一调用完整成功（`pending=1`、保留项 `REVISION=3`、两别名 `LINK:保留项`、历史 4 条）。修复前同一用例**失败**（`alias1`/保留项更新与 2 条历史残留）|同上；`evidence/logs/r02-01-red-before-fix.log`；§12|待审|

## 9. 状态表（实测摘要；完整 32 步见 `evidence/state/STATE_TABLE.md`）

|路径 / 研究号|步骤（证据前缀）|需人工/规则通过/人工已审|待审点|逻辑点|采集行|审核历史|冻结版本|审核结论|
|---|---|---|---|---|---|---|---|---|
|初始 `UAT-R02-MERGE`|`01` 初始 / `02a` 未选保留项 / `02b` 缺审核人依据|2/2/0（三步均未变）|2|4|8|2（均 `SYSTEM:CRF_RULES_V1`）|—|待审|
|合并 `UAT-R02-MERGE`|`03` 归并（保留 A-Matrix）→ `04` 确认保留项|1/2/0 → 0/2/1|1 → 0|3|8（体重 4 = A×3+B×1）|4 → 5（+2 归并 / +1 人工确认）|—|待审|
|独立 `UAT-R02-INDEP`|`05a` 初始 → `05b` 第一条 → `06` 第二条|2/2/0 → 1/2/1 → 0/2/2|2 → 1 → 0|4|8（来源各自保留）|2 → 3 → 4|—|待审|
|暂缓 `UAT-R02-DEFER`|`07a` 初始 → `07b` 暂缓 → `08` 刷新1 → `09` 刷新2|2/2/0（全程）|2|4|8|2 → 3（刷新两次后仍 3，不新增）|—|待审|
|合成例 `UAT-R02-SYNTH`|`10` 隐藏技术标识 → `11` 显示技术标识 → `12` 缺单位被阻止 → `13` 修订 kg → `14` 确认体重 → `15` 未选类型被阻止 → `16` 仅一项被阻止 → `17` 补全 是/否 → `18` 全部确认|2/0/0 → 2/0/0 → 2/0/0 → 2/0/0 → 1/0/1 → 1/0/1 → 1/0/1 → 1/0/1 → 0/0/2|2→1→0|2|2|0→1→2→3→4|—|待审|
|冲突 `UAT-R02-CONFLICT-UNIT/TYPE/OPTIONS`|`19` 单位 / `20` 类型 / `21` 选项|三组均 2/0/0|2|2|2|0（无变更）|—|待审|
|回归 `UAT-R02-REGRESS`|`22` 两条独立 → `23` 全量视图 → `24` 冻结 V1 → `25` 解锁 → `26` 修订身高值 → `27` 修订后卡片 → `28` 确认 → `29` 冻结 V2|0/2/2 → 0/2/2 →（冻结视图，库 0/2/2）→ 0/2/2 → 1/1/2 → 1/1/2 → 0/1/3 →（冻结视图，库 0/1/3）|0→1→0|4|8|4→5→6|— → [1] → [1]（解锁）→ [1,2]|待审|

> 注：冻结视图（`24`、`29`）由应用既有 `process()` 渲染“当前批次已冻结”，不显示三枚指标；表中该两行指标取数据库队列统计（`queue`）。所有其他步骤均校验“界面指标数字 == 数据库队列统计 == `snapshot.pending`”。

## 10. 未解决问题、风险与实现说明

1. **依赖未签收（风险中）**：Room 01 无 HANDOFF/REVIEW 签收证明，依赖状态为“待验证/待复核”；本房间未基于其未验收改动继续开发（基线快照中已含 Phase 1 产品）。
2. **端口差异（已说明）**：`exceptions.ps1` 默认 8502 被另一工作区进程占用，真实界面实测在 8512 用相同参数启动同一应用完成；脚本与代码未改。
3. **“归并后待审”状态（本次新增展示语义）**：归并后保留项 `REVISION=2、PENDING`，`side_status` 依据“同版本同时写入 `LINK:<保留项>` 的从属记录”判定为“归并后待审”，疑问提示“已按同一概念归并，请核对保留项的全部采集与来源…”，与人工修订后的“修订待审”区分；对应卡片 `kind=other`、动作为 独立确认/暂缓（`test_ui_uat01_merge_path` 已断言含“归并后待审”且不含“修订待审”）。
4. **归并后卡片不再并排（设计选择，请复核确认）**：归并后候选集合仅剩保留项，卡片以单侧展示全部 4 次采集与两份来源文件（`A-Matrix.docx、B-Visit.docx`），不重复并排同一数据点；如需“归并后仍双侧对照”请复核人指示。
5. **暂缓的实现方式**：沿用 `crf.storage.edit(..., REVIEW_STATUS="PENDING")`，原因前缀“暂缓：”，`REVISION+1` 写历史；`auto_review.screen` 只对 `REVISION==1` 的待审点自动通过，因此暂缓/修订/归并后刷新均不会自动通过、不新增历史；因仍为 `PENDING`，冻结仍被阻止（`test_defer_keeps_pending_and_refresh_adds_no_history`）。
6. **刷新口径**：真实界面“刷新”采用整页重载 + 重新导入同一研究号同一批文件（session 状态全部丢失后的强刷新）；AppTest 中另有 `ui.run()` 重跑覆盖。两者结果一致（2/2/0、历史不增）。
7. **合成例与样例范围**：仅 `UAT-01` 公开样例与 7 个合成 DOCX；合成例中“规则未收录单位（斤）”仅由 AppTest/纯函数用例覆盖，真实界面截图未覆盖（待验证）。
8. **未修改但需知悉的既有行为**：`study_review.py` 的“解除归并”与“修订字段”入口保留，本次未改其代码；归并后如需解除归并仍在该入口操作（本次未截图）。
9. **运行产物与忽略规则**：`study-review.sqlite`（运行时库）、`.venv/`、`.deps/`、`.tmp/` 未入库；`*.docx`、`*.log` 因 `.gitignore` 默认忽略，本提交用 `git add -f` 仅纳入 `evidence/synthetic/*.docx` 与 `evidence/logs/*.log`。
10. **缺陷状态**：独立审核发现的 **R02-01（`merge_group` 多记录归并原子性）已修复并补充三条记录成功/失败回归测试，等待复审**（详见 §12）；其余无已知功能缺陷。`REVIEW.md` 留给独立复核人，本文件“审核结论及缺陷号”列全部为“待审”，请复核人签收或退回缺陷号。
11. **R02-01 修复的影响面与兼容性**：仅 `ui/questions/actions.py`（`merge_group` 内部实现）与 `crf/workflow.py`（等价内部重构，`decide` 行为/文案/历史写入顺序不变）；未新增表、未改 UI 控件与状态机、未改冻结保护、未改数据库结构。单人归并（1 条别名）的历史条数、版本递增与“归并后待审”展示与修复前一致（既有 `test_ui_uat01_merge_path`、`test_review` 等 62 个用例全部保持通过）。

## 11. 给独立复核人的复核建议

1. 按 §8 表格逐行对照 `evidence/screenshots/`（每步截图对应当前滚动位置）与 `evidence/state/*.json`（含 `ui_metrics`、`queue_counts`、`pending`、`points`、`rows`、`history`（含 `current` 状态）、`source_ids`、`candidates`、`freeze.events`/`snapshots`）。
2. 复跑：`powershell -NoProfile -ExecutionPolicy Bypass -File .\phase1.ps1 test`（当前预期 **`65 passed`**：原 49 + Room 02 原 13 + R02-01 新增 3）；再按 `evidence/tools/README.md` 启动 8512 + Chrome 9223，运行 `run_real_ui_evidence.py`（预期 `ALL STEPS PASSED: 32 steps`；真实界面流程与截图基于 `af56796` 时点，R02-01 修复未改 UI 与单条归并行为，界面证据沿用）。
3. 代码审阅重点：`ui/questions/cards.py`（`side_status`/`_merge_event`/`conflict_reasons`/`revise_kind_for`）、`ui/questions/actions.py`（校验与错误文案、不猜填；**`merge_group` 的整组预校验与单事务 / 回滚边界，见 §12**）、`exceptions_app.py`（仅替换待审区，其余面板未动）、`render.py`（表单 key 含 sid/dp_id/revision，避免状态串用）。
4. R02-01 复审：对照 §12 的时序与红绿日志；可在本地以 `git worktree add .tmp/old 93b964a`、把当前 `tests/test_room02_questions.py` 复制过去并运行 `-k merge_group_three` 复现“修复前 2 failed, 1 passed”（见 `logs/r02-01-red-before-fix.log`），再在主分支运行得到“3 passed”（见 `logs/r02-01-phase1-test.log`）。

---

## 12. R02-01 缺陷修复说明（复审用）

### 12.1 缺陷与影响
- **缺陷号**：R02-01（Room 02 独立审核发现）。
- **位置**：`ui/questions/actions.py::merge_group`。
- **现象**：一次归并多条从属记录时逐条调用 `crf.workflow.decide`，每次 `decide` 各自 `with db: BEGIN IMMEDIATE … ` 独立提交，且校验在每条写入前才逐条进行；若第 2 条从属记录因单位/类型/选项不一致、已有从属来源、数据已变化或写库异常失败，第 1 条从属与保留项的版本递增及审核历史**已经提交**，留下“部分归并”的不一致状态（例如保留项 `REVISION=2`、别名1 已 `LINK`、别名2 仍 `PENDING`、历史多出 2 条）。
- **触发面**：仅多记录归并（`len(alias_ids) > 1`）且中途失败时；单条归并、独立确认、暂缓、修订路径不受影响。

### 12.2 修复方案
1. **整组预校验（写入前一次性完成）**：在同一事务中 `load(db, sid)` 后，先校验保留项存在；再对**全部**别名依次校验：存在、双方均未处于 `LINK:`、被归并方没有任何 `LINK:<别名>` 的从属来源、`(RESPONSE_TYPE, RESPONSE_OPTIONS, UNIT)` 三元组与保留项一致。任一不满足立即抛 `ValueError`，此时尚未执行任何 `UPDATE`/`INSERT`。
2. **单事务写入**：预校验全部通过后，在同一个 `BEGIN IMMEDIATE` 事务内逐条复用 `crf.workflow._decide_in_tx` 写入（先写别名 `LINK:<保留项>` 与其历史，再写保留项 `PENDING` 与其历史），不再调用自带事务的 `decide`。
3. **失败完整回滚**：整个写入包裹在 `with db:` 中，任何异常（包括预校验 `ValueError` 或写库中途的 `sqlite3.IntegrityError`/触发器 ABORT/约束错误）退出上下文时由 SQLite 事务整体回滚；`merge_group` 只在整个 `with db:` 成功结束后才调用 `snapshot(db, sid)` 返回。
4. **规则单一来源**：把 `decide` 内的校验与判定抽为 `crf.workflow._validate_distinct` / `_decide_in_tx`（私有），`decide` 与 `merge_group` 共用同一套规则与错误文案，避免两处校验漂移；`decide` 对外签名、事务边界、校验顺序（先查 `p != point` 再判定）与写入顺序不变。`_record` 改为返回更新后的 `Point`（既有调用方均忽略返回值）。
5. **错误文案变化（仅归并失败场景）**：三元组不一致与“已有从属来源/已归并”报错沿用 `decide` 的统一文案（“类型、选项或单位不同，请先核对”“该数据点已有从属来源，不能再次归并”“请先解除已有归并”）；卡片在冲突时本就不提供归并按钮，界面文案来自 `merge_block_reason`，不受影响。

### 12.3 事务时序（多记录归并）
```
BEGIN IMMEDIATE
  r = load(db, sid)
  校验 retained_id 存在
  for alias in aliases:            # 全组预校验，只读
      _validate_distinct(r, points[alias], points[retained_id])
  for alias in aliases:            # 逐条写入（同一事务）
      _decide_in_tx(... alias → LINK:retained, retained → PENDING, 各写 1 条历史)
      r.points 同步更新
COMMIT（with db 正常退出）/ 任何异常 → ROLLBACK（恢复全部 UPDATE 与 INSERT）
snapshot(db, sid)                  # 仅提交成功后读取返回
```

### 12.4 回归测试与红绿证据
新增 3 个用例（`clinical-crf-to-cdisc/tests/test_room02_questions.py` 的 R02-01 分组）：

| 用例 | 场景 | 修复前（`93b964a`） | 修复后（本提交） |
|---|---|---|---|
| `test_merge_group_three_records_atomic_success` | 三条同单位 `体重：___ kg` 一次归并 | 通过（原有路径无失败） | **通过**：保留项 `PENDING/REV=3`、两别名 `LINK/REV=2`、历史 4 条、`points=1`、`rows=3` 且 `SOURCE_DP_ID` 三项互异 |
| `test_merge_group_three_records_precheck_failure_changes_nothing` | 三条中第三条 `cm` 冲突（第二条合法） | **失败**：第二条已被提交（`REVISION=2`、历史 +2） | **通过**：`ValueError`；`snapshot` 与数据库原始行（`data_point`/`review_history`/`registry_event`）前后逐行相等；`history=0`、三点 `PENDING/REV=1` |
| `test_merge_group_three_records_db_failure_rolls_back_all_writes` | 三条合法，第二条别名 UPDATE 被注入触发器 ABORT（第一条与保留项已实际写入后失败） | **失败**：第一条别名与保留项的更新及 2 条历史残留 | **通过**：`sqlite3.IntegrityError`；原始行前后完全相等；`db.in_transaction=False`；移除触发器后同调用完整成功 |

- 修复前红：`evidence/logs/r02-01-red-before-fix.log` → `2 failed, 1 passed, 13 deselected in 1.49s`（在 `git worktree` 检出的 `93b964a` 上运行新测试文件）。
- 修复后绿：`evidence/logs/r02-01-phase1-test.log` → `65 passed in 28.00s`（`phase1.ps1 test`，含原 49 + Room 02 原 13 + 新增 3）。
- 复现命令（`room2` 下，独立 `.venv` 已按 `requirements-phase1.txt` 安装）：
  `powershell -NoProfile -ExecutionPolicy Bypass -File .\phase1.ps1 test`；如遇 Windows 临时目录权限，按 §8 02-C 行设置 `PYTEST_ADDOPTS="--basetemp=<room2>/.tmp/pytest"`。定向运行：`... -m pytest clinical-crf-to-cdisc/tests/test_room02_questions.py -k merge_group_three`。
- 回归面：`decide`/`unlink`/`split`/`auto_review` 既有测试、UI 合并/独立/暂缓/修订/冻结路径全部通过（62 个原用例零改动、全绿）；`test_ui_uat01_merge_path` 验证单条归并后仍然是保留项 `REVISION=2`、历史 4 条、“归并后待审”展示。

### 12.5 复审结论栏
R02-01 修复相关条目在 §8 中均标“待审”；请复审人核对代码、红绿日志与三条记录用例后，更新 `REVIEW.md` 与审核结论。
