# Room 03 独立复核 · 退回整改

审核快照 ec9254046305a872e1c59dce5af804fb9456c13a，产品 887fce6。未合并。Room01 签收仍须另核。
在解压快照根目录，将 clinical-crf-to-cdisc 加入 PYTHONPATH 并安装项目依赖。执行 python -B -m pytest -q -p no:cacheprovider --basetemp=全新空目录，68 项通过。再从根目录执行 python -B probe03.py，结果见 probe03.log。使用 scenario-03-legacy-frozen 合成契约，每例独立复制。缺失场景对照例正确报 DANGLING_REFERENCE。

|缺陷|复现及影响|修复验收|
|---|---|---|
|R03-01 高 T5|migrate.py 的 to_snapshot 导出 NOT_SUBMITTED 时丢失 submission_decision。原契约校验通过，导出再读报 EMPTY_MAPPING_NOT_SUBMITTED，人工依据无法追溯。|完整保留状态、人员、原因、依据及规则引用。增加明确不提交往返测试，兼顾旧数据缺失字段。|
|R03-02 高 T4|validate.py 将冻结版本从 1 改为 999999 仍通过。当前仅核对研究、批次及摘要长度，无法确认对应冻结事件存在。|提供可信冻结事件核验入口，比对版本与摘要。无事件资料标未核验，错误版本拒绝并定位。|
|R03-03 中 T2|validate.py 接受重复的第一条 PRIMARY 关联，来源集合去重后无法发现重复。|检查 link_id 和业务关联组合唯一性，拒绝重复，保留合法多对多。|

整改后补充三项回归用例和全量结果再复审。此次复核未独立重建全部合成证据。

2026-12-31 · room/03-registry · [复现脚本](probe03.py) · [日志](probe03.log)。将脚本复制至被审快照根目录运行。
