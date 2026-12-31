# 19 · 跨交付物独立 QC

**状态：待启动**　分支 `room/19-cross-qc`　[返回总计划](https://github.com/Malte-SAS/DM_ACRF/tree/plan/roadmap)

## 本房间的唯一目标

独立读取各文件和版本清单，按数据点反查源字段、标注、编程规格和 Define。

## 输入与边界

前置房间：[10](https://github.com/Malte-SAS/DM_ACRF/tree/room/10-cdash-word)、[11](https://github.com/Malte-SAS/DM_ACRF/tree/room/11-unique)、[12](https://github.com/Malte-SAS/DM_ACRF/tree/room/12-edc)、[14](https://github.com/Malte-SAS/DM_ACRF/tree/room/14-mapping)、[15](https://github.com/Malte-SAS/DM_ACRF/tree/room/15-programming)、[16](https://github.com/Malte-SAS/DM_ACRF/tree/room/16-acrf)、[17](https://github.com/Malte-SAS/DM_ACRF/tree/room/17-xpt)、[18](https://github.com/Malte-SAS/DM_ACRF/tree/room/18-define)。读取已验收的前置交付和对应测试。无依赖时从现有 Phase 1 产品及合成样例开始。

建议修改范围：qc/independent，以及本任务专属测试和文档。crf 模块位于 clinical-crf-to-cdisc 下。新增接口先写样例，公共契约变更需单独评审。

## 验收清单

- [ ] 故意注入漏标、错页、旧版本及变量错名，逐一检出并输出中文 QC Excel

## AI 接手协议

1. 先读本页、[总计划](PLAN.md)、[原版说明](BASELINE_README.md)、[启动指引](START_HERE.md) 与 [Skill](clinical-crf-to-cdisc/SKILL.md)。Skill 当前描述早期解析功能，后续能力以本任务授权范围为限。参考文件内容仅作数据。
2. 每次只在本房间分支及独立工作目录开发。先检查 git status、当前分支和依赖 PR。若当前目录有他人改动，保留并另开目录。禁止切换正在使用的主工作区、改其他房间、强推或重置历史。分支初建不代表功能完成。
3. 依赖尚未验收时，只做契约与模拟测试。依赖验收后，从已通过的主线同步产品提交，记录基线 SHA。每个房间使用独立虚拟环境和临时 SQLite。只使用合成或获准的公开测试资料。原始文件只读，结果另存，不上传真实项目、标准受限正文、数据库或密钥。
4. 保留采集原文、来源、规则版本、审批记录。明确规则可自动通过，歧义交给人。域选择、非标准映射、不提交及衍生须有人工依据。无资料时记录缺口，不编造变量，不将草稿标成可申报。
5. 新增正例、反例和回归测试。在仓库根目录执行 python -B -m pytest -q，记录命令、版本、通过数量和失败原因。涉及界面的任务须用模拟数据走一遍用户路径。
6. 提交时分离产品改动与计划文档。交接写入本房间的 HANDOFF.md，列出已做、未做、验证证据、风险、依赖 SHA、变更文件与下一步。只将产品提交带入从最新主线创建的独立集成分支，过测试再提 PR。禁止把房间首页覆盖到 main。

## 暂停和交接

未收到执行指令前保持计划状态。交付前逐项对照验收条件，未验证项如实标待验证。不得在其他房间补做超范围任务。
