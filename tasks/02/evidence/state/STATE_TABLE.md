# Room 02 真实界面实测状态表

由 `_tools/room2_evidence.py` 驱动真实 Chrome（headless, CDP）访问本机 Streamlit `http://127.0.0.1:8512` 后，从应用数据库 `room2/study-review.sqlite` 导出生成。
每个场景均使用独立的新研究号；输入仅 UAT-01 公开样例与 `synthetic/` 合成 DOCX。

| 场景 | 步骤 | 研究号 | 需人工/规则通过/人工已审 | 待审点 | 逻辑点 | 采集行 | 审核历史 | 冻结版本 | 锁定 | 证据 | 说明 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 合并路径 | 01-init-same-name | UAT-R02-MERGE | 2/2/0 | 2 | 4 | 8 | 2 | — | 否 | `screenshots/01-init-same-name.png`；`state/01-init-same-name.json` | 初始：仅两条体重同名待审，身高与测量日期规则通过，历史仅两条规则记录 |
| S1 合并路径 | 02a-merge-retain-required | UAT-R02-MERGE | 2/2/0 | 2 | 4 | 8 | 2 | — | 否 | `screenshots/02a-merge-retain-required.png`；`state/02a-merge-retain-required.json` | 阻止：未明确保留项，未产生任何变更 |
| S1 合并路径 | 02b-merge-actor-required | UAT-R02-MERGE | 2/2/0 | 2 | 4 | 8 | 2 | — | 否 | `screenshots/02b-merge-actor-required.png`；`state/02b-merge-actor-required.json` | 阻止：未填归并审核人与依据，未产生任何变更 |
| S1 合并路径 | 03-merged-retained-pending | UAT-R02-MERGE | 1/2/0 | 1 | 3 | 8 | 4 | — | 否 | `screenshots/03-merged-retained-pending.png`；`state/03-merged-retained-pending.json` | 合并后 1/2/0：保留项 A-Matrix 回到待审，B 归并为从属来源；核对四次采集及来源 |
| S1 合并路径 | 04-merge-confirmed | UAT-R02-MERGE | 0/2/1 | 0 | 3 | 8 | 5 | — | 否 | `screenshots/04-merge-confirmed.png`；`state/04-merge-confirmed.json` | 确认保留项后 0/2/1：归并后的体重点已人工复核 |
| S2 独立路径 | 05a-indep-before | UAT-R02-INDEP | 2/2/0 | 2 | 4 | 8 | 2 | — | 否 | `screenshots/05a-indep-before.png`；`state/05a-indep-before.json` | 独立路径起点：2/2/0 |
| S2 独立路径 | 05b-indep-first-confirmed | UAT-R02-INDEP | 1/2/1 | 1 | 4 | 8 | 3 | — | 否 | `screenshots/05b-indep-first-confirmed.png`；`state/05b-indep-first-confirmed.json` | 逐条确认第一条后 1/2/1，剩余 1 张卡片仍待审 |
| S2 独立路径 | 06-indep-both-confirmed | UAT-R02-INDEP | 0/2/2 | 0 | 4 | 8 | 4 | — | 否 | `screenshots/06-indep-both-confirmed.png`；`state/06-indep-both-confirmed.json` | 两条分别确认独立后 0/2/2：两个体重概念及来源分别保留 |
| S3 暂缓路径 | 07a-defer-before | UAT-R02-DEFER | 2/2/0 | 2 | 4 | 8 | 2 | — | 否 | `screenshots/07a-defer-before.png`；`state/07a-defer-before.json` | 暂缓前 2/2/0，历史 2 条 |
| S3 暂缓路径 | 07b-defer-still-pending | UAT-R02-DEFER | 2/2/0 | 2 | 4 | 8 | 3 | — | 否 | `screenshots/07b-defer-still-pending.png`；`state/07b-defer-still-pending.json` | 暂缓后仍 2/2/0：不计入已审，历史 +1 且原因为 暂缓：… |
| S3 暂缓路径 | 08-refresh1-still | UAT-R02-DEFER | 2/2/0 | 2 | 4 | 8 | 3 | — | 否 | `screenshots/08-refresh1-still.png`；`state/08-refresh1-still.json` | 刷新第 1 次（整页重载+重新导入）后仍 2/2/0，历史不新增 |
| S3 暂缓路径 | 09-refresh2-still | UAT-R02-DEFER | 2/2/0 | 2 | 4 | 8 | 3 | — | 否 | `screenshots/09-refresh2-still.png`；`state/09-refresh2-still.json` | 刷新第 2 次（整页重载+重新导入）后仍 2/2/0，历史不新增 |
| S4 合成例（缺单位/选项不明） | 10-synth-default-hidden-tech | UAT-R02-SYNTH | 2/0/0 | 2 | 2 | 2 | 0 | — | 否 | `screenshots/10-synth-default-hidden-tech.png`；`state/10-synth-default-hidden-tech.json` | 合成输入「体重 ___」「是否用药 □是 □」：初始 2/0/0，默认隐藏技术标识 |
| S4 合成例（缺单位/选项不明） | 11-synth-show-tech | UAT-R02-SYNTH | 2/0/0 | 2 | 2 | 2 | 0 | — | 否 | `screenshots/11-synth-show-tech.png`；`state/11-synth-show-tech.json` | 勾选 显示技术标识（追溯用） 并展开后，可追溯 DP_ID/SOURCE_XPATH；业务区不变 |
| S4 合成例（缺单位/选项不明） | 12-missing-unit-blocked | UAT-R02-SYNTH | 2/0/0 | 2 | 2 | 2 | 0 | — | 否 | `screenshots/12-missing-unit-blocked.png`；`state/12-missing-unit-blocked.json` | 阻止：未填单位直接保存，提示由人工填写且系统不猜填；点位未变 |
| S4 合成例（缺单位/选项不明） | 13-unit-revised-pending | UAT-R02-SYNTH | 2/0/0 | 2 | 2 | 2 | 1 | — | 否 | `screenshots/13-unit-revised-pending.png`；`state/13-unit-revised-pending.json` | 人工填写单位 kg 后 2/0/0：体重变为 修订待审，未自动通过 |
| S4 合成例（缺单位/选项不明） | 14-synth-weight-confirmed | UAT-R02-SYNTH | 1/0/1 | 1 | 2 | 2 | 2 | — | 否 | `screenshots/14-synth-weight-confirmed.png`；`state/14-synth-weight-confirmed.json` | 确认修订后的体重点后 1/0/1；剩余 1 张选项不明卡片 |
| S4 合成例（缺单位/选项不明） | 15-missing-options-type-required | UAT-R02-SYNTH | 1/0/1 | 1 | 2 | 2 | 2 | — | 否 | `screenshots/15-missing-options-type-required.png`；`state/15-missing-options-type-required.json` | 阻止：未选响应类型直接保存，提示先选择单选或多选；点位未变 |
| S4 合成例（缺单位/选项不明） | 16-missing-options-one-option-blocked | UAT-R02-SYNTH | 1/0/1 | 1 | 2 | 2 | 2 | — | 否 | `screenshots/16-missing-options-one-option-blocked.png`；`state/16-missing-options-one-option-blocked.json` | 阻止：响应类型=单选但仅 1 个选项，提示至少填写两个选项；点位未变 |
| S4 合成例（缺单位/选项不明） | 17-options-revised-pending | UAT-R02-SYNTH | 1/0/1 | 1 | 2 | 2 | 3 | — | 否 | `screenshots/17-options-revised-pending.png`；`state/17-options-revised-pending.json` | 人工补全 是/否 并选 单选 后 1/0/1：是否用药 修订待审，未自动通过 |
| S4 合成例（缺单位/选项不明） | 18-synth-all-confirmed | UAT-R02-SYNTH | 0/0/2 | 0 | 2 | 2 | 4 | — | 否 | `screenshots/18-synth-all-confirmed.png`；`state/18-synth-all-confirmed.json` | 两张合成问题卡修订并确认后 0/0/2，pending=0 |
| S5a 冲突阻止归并（单位） | 19-conflict-unit-blocked | UAT-R02-CONFLICT-UNIT | 2/0/0 | 2 | 2 | 2 | 0 | — | 否 | `screenshots/19-conflict-unit-blocked.png`；`state/19-conflict-unit-blocked.json` | 同名冲突（单位）说明原因并阻止归并；仍可独立确认或暂缓 |
| S5b 冲突阻止归并（类型） | 20-conflict-type-blocked | UAT-R02-CONFLICT-TYPE | 2/0/0 | 2 | 2 | 2 | 0 | — | 否 | `screenshots/20-conflict-type-blocked.png`；`state/20-conflict-type-blocked.json` | 同名冲突（类型）说明原因并阻止归并；仍可独立确认或暂缓 |
| S5c 冲突阻止归并（选项） | 21-conflict-options-blocked | UAT-R02-CONFLICT-OPTIONS | 2/0/0 | 2 | 2 | 2 | 0 | — | 否 | `screenshots/21-conflict-options-blocked.png`；`state/21-conflict-options-blocked.json` | 同名冲突（选项）说明原因并阻止归并；仍可独立确认或暂缓 |
| S6 回归（冻结/解锁/身高修订） | 22-regress-both-independent | UAT-R02-REGRESS | 0/2/2 | 0 | 4 | 8 | 4 | — | 否 | `screenshots/22-regress-both-independent.png`；`state/22-regress-both-independent.json` | 回归前置：两条体重分别独立确认后 0/2/2，可冻结 |
| S6 回归（冻结/解锁/身高修订） | 23-regress-all-points | UAT-R02-REGRESS | 0/2/2 | 0 | 4 | 8 | 4 | — | 否 | `screenshots/23-regress-all-points.png`；`state/23-regress-all-points.json` | 查看全部记录视图：展示采集场景与版本记录表单 |
| S6 回归（冻结/解锁/身高修订） | 24-regress-frozen-v1 | UAT-R02-REGRESS | 0/2/2（冻结视图，数据库统计） | 0 | 4 | 8 | 4 | [1] | 是 | `screenshots/24-regress-frozen-v1.png`；`state/24-regress-frozen-v1.json` | 冻结 V1：界面提示 当前批次已冻结（冻结视图不显示指标行），批次只读；数据库队列 0/2/2 |
| S6 回归（冻结/解锁/身高修订） | 25-regress-unlocked | UAT-R02-REGRESS | 0/2/2 | 0 | 4 | 8 | 4 | [1] | 否 | `screenshots/25-regress-unlocked.png`；`state/25-regress-unlocked.json` | 解锁：保留历史，界面提示没有待审数据点；批次可再次修改 |
| S6 回归（冻结/解锁/身高修订） | 26-regress-height-revised-pending | UAT-R02-REGRESS | 1/1/2 | 1 | 4 | 8 | 5 | [1] | 否 | `screenshots/26-regress-height-revised-pending.png`；`state/26-regress-height-revised-pending.json` | 全量视图修订身高字段为 身高值 并保存：重新待审，1/1/2 |
| S6 回归（冻结/解锁/身高修订） | 27-regress-revised-card | UAT-R02-REGRESS | 1/1/2 | 1 | 4 | 8 | 5 | [1] | 否 | `screenshots/27-regress-revised-card.png`；`state/27-regress-revised-card.json` | 修订后回到卡片视图：待确认：身高值（修订待审），须再次人工确认 |
| S6 回归（冻结/解锁/身高修订） | 28-regress-height-confirmed | UAT-R02-REGRESS | 0/1/3 | 0 | 4 | 8 | 6 | [1] | 否 | `screenshots/28-regress-height-confirmed.png`；`state/28-regress-height-confirmed.json` | 确认修订后的身高值点：0/1/3，pending=0 |
| S6 回归（冻结/解锁/身高修订） | 29-regress-frozen-v2 | UAT-R02-REGRESS | 0/1/3（冻结视图，数据库统计） | 0 | 4 | 8 | 6 | [1, 2] | 是 | `screenshots/29-regress-frozen-v2.png`；`state/29-regress-frozen-v2.json` | 重新冻结为 V2（冻结视图不显示指标行；数据库队列 0/1/3）：V1 快照保留原字段 身高，V2 含 身高值 |
