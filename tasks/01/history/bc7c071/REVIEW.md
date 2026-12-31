# Room 01 技术复核

2026-12-31，Codex（原执行助手重新复跑，未代签人工审批）。技术测试通过，无阻断缺陷。待总监独立签收。

复核版本 bc7c071d310a192229d78c2f504d7965fd02036e，产品基线 7b60e10c7f411e078eafe9ba26e020560b08e0b3，无上游依赖。相对任务起点 76b3c37 仅新增 tests/baseline 与 tasks/01 交付材料。集成仅考虑 8eb48c2，保留主线首页。

|项目|复核结果|证据|
|---|---|---|
|01-A|通过。49 个不同节点逐项匹配原清单、回归表和本轮通过记录。Python 3.13.12，SQLite 3.50.4，依赖版本逐项相符。|[简报](recheck/run.txt)、[逐项结果](recheck/results.txt)|
|01-B|通过。共享路径反例及双进程用例均通过。甲历史 2→3，乙 2→2，输入摘要不变。|[隔离记录](recheck/isolation.txt)|
|01-C|通过。另生成两份段落式 Word，分别采集体重与腰围、体重与检查日期。复用并行流程，额外只读查询两库，各仅有本研究，历史各 3、2 条，原件摘要不变。|[抽查脚本](recheck/check.py)、[抽查结果](recheck/sample.txt)|

复跑使用 HANDOFF.md 的独立环境和临时目录设置。依次运行 python -B -m pytest -q、python -B -m pytest -v（输出至 tasks/01/recheck/results.txt）、python -B -m pytest tests/baseline -s -q、python -B tasks/01/recheck/check.py。抽查文件在临时目录生成，摘要随 Word 元数据而变，仅比较同次前后值。未验证全新安装或共享数据库并发写入。未合并、未发布。
