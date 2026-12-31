# 真实界面证据驱动脚本（存档）

本目录存档了生成本房间 `screenshots/`、`state/`、`logs/real-ui-run.log` 所用的脚本，
便于独立复核人复跑（工作区根目录另有同名工作副本 `_tools/room2_evidence.py` 与 `_tools/room2_browser.py`）：

- `run_real_ui_evidence.py`：按 `ROOM02_DISPATCH.md` 的工作顺序驱动真实 Chrome 访问本机 Streamlit，
  逐步骤校验「界面指标 == 数据库队列统计」，保存全页截图，并从应用数据库导出状态 JSON；
- `cdp_driver.py`：基于 Chrome DevTools Protocol（`websockets`）的最小驱动，含 Streamlit 控件适配
  （真实鼠标点击 checkbox、React-ARIA 下拉框选项、textarea、expander、等待运行结束等）。

## 复现前提

1. 独立虚拟环境（Python 3.13.14，依赖见 `../logs/env.txt`），离线安装自工作区 `../_wheels`（49 个 wheel）。
2. 在 `room2` 根目录以 8512 端口启动应用（**8502 在本机被另一工作区进程占用，未改动 `exceptions.ps1`**）：

   ```powershell
   $env:PYTHONPATH = "$PWD;$PWD\clinical-crf-to-cdisc;$PWD\.deps"
   $env:PYTHONDONTWRITEBYTECODE = "1"
   .\.venv\Scripts\python.exe -B -m streamlit run exceptions_app.py --server.address 127.0.0.1 --server.port 8512 --server.headless true --global.developmentMode false --browser.gatherUsageStats false
   ```

3. 以 headless Chrome 启动调试端口（本次实测 Chrome 159.0.8154.113，CDP 1.3）：

   ```powershell
   chrome --headless=new --remote-debugging-port=9223 --user-data-dir=.tmp\chrome-profile about:blank
   ```

4. 运行（脚本会先删除 `room2/study-review.sqlite` 这一运行时数据库，保证研究号可复现；该文件已被 `.gitignore` 忽略）：

   ```powershell
   .\.venv\Scripts\python.exe -u tasks\02\evidence\tools\run_real_ui_evidence.py
   ```

预期输出最后两行：`ALL STEPS PASSED: 32 steps ...` 与 `state table written: ...STATE_TABLE.md`。
每个场景使用独立新研究号（`UAT-R02-MERGE / INDEP / DEFER / SYNTH / CONFLICT-UNIT / CONFLICT-TYPE /
CONFLICT-OPTIONS / REGRESS`），输入仅 `UAT-01/` 公开样例与 `synthetic/` 合成 DOCX，不涉及任何真实项目数据。
