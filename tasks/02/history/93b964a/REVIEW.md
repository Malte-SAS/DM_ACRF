# Room 02 独立审核 | 暂缓签收

审核对象 origin/room/02-review-ui 93b964a，产品 af56796，依赖 origin/room/01-baseline 088d1e2。远端 tasks/01 未见 REVIEW.md，依赖待验证。

在独立快照中将 clinical-crf-to-cdisc 和本地 .deps 加入 PYTHONPATH，运行 python -B -m pytest -q --basetemp=tmp93。62 项通过，详见 audit2.log。采用 Streamlit AppTest，未独立重跑 Chrome。

- 02-A 三类卡片、隐藏技术标识及冲突拦截测试通过。
- 02-B UAT-01 合并、独立、暂缓刷新、冻结解锁回归通过。扩展场景 R02-01 需修复。
- 02-C 交付含截图与日志，自动化回归通过。待补扩展场景证据及上游签收。

## R02-01 多条归并失败后残留部分修改

在审核快照根目录运行 python -B repro.py（见 repro.py 和 repro.log）。构造三个体重字段 kg、kg、cm，保留第一条，依次归并第二和第三条。ui/questions/actions.py 的 merge_group 在循环中逐条调用 decide。第三条因单位冲突报错后，第二条已变为 LINK，违反函数声明的失败保持不变。常规界面对已知单位冲突会隐藏归并，复现范围为动作层直接调用。

修复时先校验全组，再确保所有写入及历史在同一事务中成功或回滚。补测末项冲突、末项有从属记录和正常三条归并。失败时逐项比对状态、版本及历史均不变。提交新 SHA 后复测。
