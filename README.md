# DM_ACRF
制作ACRF的

# DM_ACRF · 在家继续开发

当前版本为 Phase 1。使用 exceptions.ps1 启动例外审核。尚未实现 CDISC 映射及 aCRF 生成。下一个待办是将待审例外改成中文业务问题卡片，展示原文、疑问、建议及简明选项。

Windows PowerShell，推荐 Python 3.13，在仓库根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-phase1.txt
$env:Path = "$PWD\.venv\Scripts;$env:Path"
.\exceptions.ps1
```

若脚本执行被限制，在根目录直接运行以下命令。

```powershell
$env:PYTHONPATH = "$PWD;$PWD\clinical-crf-to-cdisc"
.\.venv\Scripts\python.exe -m streamlit run exceptions_app.py --server.address 127.0.0.1 --server.port 8502 --global.developmentMode false
```

访问 http://127.0.0.1:8502/ 。见 [例外审核 UAT](UAT-01/AUTO_REVIEW.md)。使用 UAT-01 下两个模拟 Word，预期 2 个自动通过、2 个同名候选待审。运行 `.\.venv\Scripts\python.exe -m pytest -q` 验证测试。原机数据库、实际研究数据、依赖目录和审核记录不随代码同步。仅使用可信空白文档。

