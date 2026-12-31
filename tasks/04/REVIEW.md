# Room04 独立技术复审通过

2026-12-31，Codex。仅覆盖 room/04-word 提交 029c3c551419af315df1344c0d9a2b4a8ab08430。R04-01 关闭，无待整改项。正式技术签收及业务审批另行记录。本次未合并产品。

交付前核对 task-hub 0e72ec2，上游 Room03 ff91226 已正式技术签收。[初审及证据](history/a0ab387/REVIEW.md)已归档。修复 d0bc5fb 增加 OLE 容器和 Word FIB 校验，029c3c5 更新交接与证据，并更正集成签收表述。

## 复现与验收

使用独立交付快照及项目 .deps，在根目录运行以下命令。将本目录两个审核脚本复制到快照根目录后执行。真实转换使用交付的合成样本。

- python -B -m pytest -q --basetemp=.audit，[119 项全通过](regression.log)。
- python -B repro.py，[原始八字节反例](repro.log)返回 CORRUPT_FILE，无成功记录，改名 DOCX 可正常导入。
- python -B cuts.py，[独立抽查](cuts.log)覆盖 171 个截断位置，分别禁用转换器和提供可记录调用的模拟转换器。342 次均判损坏，调用为零，摘要一致。合法 DOC 缺转换器仍返回 MISSING_CONVERTER。
- python -B evidence/04/make_evidence.py，[实测汇总](evidence_summary.json)。04-A 原件摘要不变，五类异常样本均在转换前拒绝。04-B Word COM 16.0 实转与直接导入均成功，字段集合、内容、合并范围无差异，来源差异仅文件名和原件摘要。04-C 损坏、超时、缺转换器分类正确，失败无成功记录，重试成功，临时目录无残留。
