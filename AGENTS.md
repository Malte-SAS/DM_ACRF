# DM_ACRF 审核流程

每次启动、整改前和交付前，先从项目远端读取最新 codex/task-hub 分支的 [审核总表](https://github.com/Malte-SAS/DM_ACRF/blob/codex/task-hub/REVIEWS.md)，再读本人房间和上游房间的 tasks/NN/REVIEW.md。可执行 git fetch origin codex/task-hub 后用 git show origin/codex/task-hub:tasks/03/REVIEW.md 查询，替换两位编号即可。无需切换产品分支。无法联网时记录未核验，禁止沿用旧结论签收。

执行 AI 收到退回结论后直接按缺陷号整改，在执行分支 HANDOFF.md 逐条记录修复提交、复跑命令、结果和证据，提交复审。仅复核人更新审核结论。技术通过和正式签收分开记录，结果只覆盖注明的版本。

审核 AI 每次审核或复审后，必须在独立的最新 codex/task-hub 副本中，将上版报告与证据按提交号归档，更新 tasks/NN/REVIEW.md、证据及 REVIEWS.md 对应行。写明审核日期、分支和提交号、结论、签收状态、缺陷处理、复现与验收条件。仅推送审核材料到 codex/task-hub，核对远端提交和报告后再报告已发布。冲突时保留双方记录，禁止强推。失败时明确标注未同步。无需用户转发。
