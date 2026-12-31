# Room03 正式技术签收

2026-12-31，审核人 Codex。分支 room/03-registry，提交 ff91226c9f44fd0c026c768a190466698740f4ea。技术复核通过，正式技术签收完成。仅覆盖该提交，业务人工审批另行记录，未合并产品。

唯一上游 [Room01](../01/REVIEW.md) 已签收 bc7c071。原交接引用的 088d1e2 未包含该交付，本轮直接使用已签收的隔离测试，两项均通过。集成时需采用已签收版本。

## 验收与缺陷

- 03-A 至 03-C 通过。核对契约和合成场景，跨访视、多来源、旧快照往返、空映射保留待判及引用校验均符合预期。全套 71 项通过。
- R03-01 维持关闭。人工不提交决定与理由随快照导出。
- R03-02 维持关闭。缺外部事件或仅同步修改内嵌版本时为 UNVERIFIED，严格模式返回 1。外部事件匹配为 VERIFIED，冲突时拒绝。外部事件由合成记录模拟，生产来源可信度由调用方保证。
- R03-03 维持关闭。重复关联和悬空场景均被拒绝。

无未关闭阻断缺陷。[核签日志](signoff.txt) · [上游明细](upstream.txt) · [上版报告与证据](history/cf91639/REVIEW.md)

## 复现

在该提交独立工作树使用 Python 3.13.12、pytest 9.2.0，临时目录指向各自 .venv，将根目录和 clinical-crf-to-cdisc 加入 PYTHONPATH。将 bc7c071 的 tests/baseline 与当前 UAT-01 按原目录结构复制到 .venv/probe。依次执行 python -B -m pytest -q、python -B -m pytest .venv/probe/tests/baseline -q 和 python -B [专项脚本](probe03.py)（从根目录指定脚本绝对路径）。
