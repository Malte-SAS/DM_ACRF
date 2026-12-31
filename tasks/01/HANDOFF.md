# Room 01 基线交接

2026-12-31 执行完成，待开发总监独立复跑。产品为本地 main 7b60e10c7f411e078eafe9ba26e020560b08e0b3，无前置房间。任务版本 76b3c37，测试提交 8eb48c2。未改产品，未集成或发布。

|目标|产品 / 依赖|复现步骤|预期与实测|证据（本目录）|审核及缺陷号|
|---|---|---|---|---|---|
|01-A|7b60e10 / 无|执行下方收集、简报和详报|49 项全部通过，收集与通过清单逐项同序，无缺测|nodes.txt、run.txt、results.txt、regression.md、requirements.txt|待审|
|01-B|7b60e10 / 无|最后一行运行两个独立进程及同路径反例|共用路径被拒绝。甲仅首个体重改名，历史 2→3，乙重开后快照完全一致，历史 2→2，均符合预期|isolation.txt 含进程号、临时库路径和字段对照|待审|
|01-C|7b60e10 / 无|比较两份输入前后 SHA-256 和固定值|两个摘要各自一致，乙新增 0 条，回归差异 0 项|isolation.txt、regression.md、../../tests/baseline/inputs.json|待审|

## 独立复跑

Windows Python 3.13.12，SQLite 3.50.4，pytest 9.2.0。原样使用 UAT-01 的 A-Matrix.docx 和 B-Visit.docx 合成空白样例，预期各研究两条系统审核、两条体重待审。新增 tests/baseline/test_isolation.py 和 inputs.json。pytest.ini 默认只收集原测试，最后一行需单独运行。

~~~powershell
python -m venv .venv
$env:Path="$PWD\.venv\Scripts;$env:Path"
python -m pip install -r tasks/01/requirements.txt
$env:TMP="$PWD\.venv"
$env:TEMP=$env:TMP
$env:PYTHONUTF8="1"
python -B -m pytest --collect-only -q
python -B -m pytest -q
python -B -m pytest -v
python -B -m pytest tests/baseline -q -s
~~~

本次从本机 .deps 和系统安装包复制到独立虚拟环境，首次缺包导致收集失败，补齐后默认临时目录权限导致 15 项错误。将 TEMP、TMP 指向房间虚拟环境后全部通过。版本清单取自运行环境，未验证联网全新安装。临时库会轮换，不纳入 Git。各房间需在各自工作树使用独立 .venv，测试通过 tmp_path 自动分配输出目录。隔离结论仅覆盖独立库，不涉及共享库并发写入。

2026-12-31 参考 [pytest stable 的 tmp_path](https://docs.pytest.org/en/stable/how-to/tmp_path.html) 和 [Python 3.13 sqlite3 事务控制](https://docs.python.org/3.13/library/sqlite3.html#transaction-control)。验收阈值来自任务书。下一步由总监独立复跑并另用合成样例抽查，填写 REVIEW.md。
