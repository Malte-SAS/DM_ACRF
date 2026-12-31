# 第一批产品集成 | 2026-12-31

产品基线 7b60e10，依次合并 01 bc7c071、02 c5bc7c5、03 ff91226。01 采用本地签收快照，远端分支头 088d1e2 缺隔离测试。README 冲突保留产品首页。未修改产品逻辑。

[联合回归明细](results.txt) 共 90 项通过。默认收集隔离测试。新增 UAT-01 覆盖体重归并、保留项人工确认、快照转契约及原始来源校验。初跑默认临时目录权限不足，改用独立目录。初版联测误以为归并即完成，按界面流程校正为待审 2 → 1 → 0。

在独立副本根目录使用 PowerShell 7，依赖位于上级 .deps。

    $env:PYTHONUTF8="1"
    $env:PYTHONPATH="$PWD;$PWD/clinical-crf-to-cdisc;$PWD/../.deps"
    New-Item -ItemType Directory -Force .venv/tmp | Out-Null
    $env:TMP=$env:TEMP="$PWD/.venv/tmp"
    python -B -m pytest -v

启动核验 task-hub d889683。恢复连接后交付前再次核验远端 d889683，01、02、03 签收版本均与集成提交一致。59370e5 复跑 90 项全部通过，用时 24.86 秒。待独立复审。仅执行自测，未作集成正式签收或业务审批。
