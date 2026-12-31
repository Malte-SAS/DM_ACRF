# Room 01 独立技术审核

2026-12-31，Codex 独立审核代理。技术结论为通过。正式技术签收已完成，保留业务人工审批。无上游依赖，无待处理缺陷，无需整改。

仅签收 room/01-baseline 交付快照 bc7c071d310a192229d78c2f504d7965fd02036e，不覆盖分支当前头或其他提交。产品基线 7b60e10c7f411e078eafe9ba26e020560b08e0b3。相对 76b3c37 仅新增 tests/baseline 和 tasks/01 材料。交付前复查 codex/task-hub 3e40de5。未执行产品合并或发布。

|目标|验收条件和独立实测|证据|
|---|---|---|
|01-A 通过|Python 3.13.12、SQLite 3.50.4，依赖清单相符。原清单、逐项回归表、本次收集和通过记录同序一致，49 个不同节点全部通过。|[收集](independent/nodes.txt)、[简报](independent/run.txt)、[逐项记录](independent/results.txt)、[比对](independent/sample.txt)|
|01-B 通过|共享路径反例和双进程隔离均通过。两库路径不同，甲仅首个体重改名，历史 2→3，乙重开快照一致，历史 2→2。|[隔离记录](independent/isolation.txt)|
|01-C 通过|两原件前后摘要与固定值一致。另生成身高后接体重、出生日期后接体重两份空白 Word，复用双进程流程，输入摘要各自不变。只读查询每库仅有本研究，甲乙历史分别 3、2 条。|[抽查脚本](independent/check.py)、[抽查结果](independent/sample.txt)|

## 复现

在被审提交根目录新建独立虚拟环境，按 tasks/01/HANDOFF.md 设置 PATH、TMP、TEMP、PYTHONUTF8。此次使用 python -m venv --without-pip .venv，经 .pth 只读引用执行环境的 site-packages。未验证全新安装或共享数据库并发写入。将本报告旁的 independent/check.py 放到 audit-out/independent/。使用 PowerShell 7 执行以下命令。

~~~powershell
python -B -m pytest --collect-only -q > audit-out/independent/nodes.txt
python -B -m pytest -q > audit-out/independent/run.txt
python -B -m pytest -v > audit-out/independent/results.txt
python -B -m pytest tests/baseline -q -s > audit-out/independent/isolation.txt
python -B audit-out/independent/check.py > audit-out/independent/sample.txt
~~~

脚本改自上一轮 recheck/check.py，增加本次收集清单对照并更换样例及字段顺序。动态 Word 摘要仅在同次运行内比较。

[上一轮自测与证据](history/bc7c071/REVIEW.md) 来自审核中心 3e40de5。远端 room/01-baseline 仍为 088d1e2，未包含本次签收交付。
