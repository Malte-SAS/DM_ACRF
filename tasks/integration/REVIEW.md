# 第一批产品集成独立复审

2026-12-31，Codex 在独立副本复验 codex/batch1-integration 提交 dc1a001a4da439fb318a36cc54b4d934ee82d665。技术复审通过，可从 main 7b60e10 快进合并。集成正式签收未执行，业务审批另行记录。首次建立本批审核记录，无前版归档。

交付前核对 task-hub d889683 的总表及 01、02、03 报告。签收版本 bc7c071、c5bc7c5、ff91226 均为被审提交祖先。按三个签收树与产品基线比对，保留产品首页，差异限于 pytest.ini、联合测试及两份交接材料。未发现新增阻断缺陷，R02-01、R03-01 至 R03-03 无复发迹象。

## 验收与复现

[逐项复跑](regression.txt) 90 项全部通过，含隔离、界面、事务回滚、契约与冻结事件校验。[专项脚本](probe.py) 分别选择两份 UAT-01 体重记录为保留项，归并后待审 1，确认后为 0。冻结 V1 并通过契约往返后，两个采集来源仍对应同一保留项，17 个来源标识及 5 条历史均保留。[专项输出](probe.txt)。初版探针误查从属项独立记录，按 workflow.snapshot 的规范化逻辑改查 source_ids 与行级 SOURCE_DP_ID，产品未改。

在被审提交干净副本按 tasks/integration/HANDOFF.md 设置 Python 3.13.12、上级 .deps、临时目录和环境变量。审核中心副本位于同级 hub-b1。PowerShell 7 执行下列命令，要求全套通过且两次专项均 PASS。未验证全新依赖安装或生产环境。

    python -B -m pytest -v
    $env:PYTHONPATH+=";$PWD/clinical-crf-to-cdisc/tests"
    python -B ../hub-b1/tasks/integration/probe.py
