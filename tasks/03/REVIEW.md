# Room03 独立复审 · 退回整改

2026-12-31，room/03-registry，d27fa798d43476d678738da7dce00edcc9bfa806，产品 2aeeccb。未签收。Room01 仍待独立签收。[上轮报告](history/ec92540/REVIEW.md)

在独立快照根目录将项目依赖与 clinical-crf-to-cdisc 加入 PYTHONPATH，运行 python -B -m pytest -q -p no:cacheprovider --basetemp=tmp03，71 项全过，见[回归记录](regression.log)。复制[复核脚本](probe03.py)到快照根目录运行 python -B probe03.py，见[实测日志](probe03.log)。

|缺陷|复审结果|
|---|---|
|R03-01 关闭|明确不提交的人工判定导出保留，重读校验通过。|
|R03-03 关闭|重复关联触发 DUPLICATE_LINK。缺失场景对照例触发 DANGLING_REFERENCE。|
|R03-02 部分修复，仍阻断|只改引用版本会被拒绝。外部事件为空时返回 UNVERIFIED，原始事件匹配时通过。默认路径仍把同一待审文件中的事件当作独立核验依据。|

## R03-02 剩余整改与验收

使用 scenario-03-legacy-frozen 合成契约，保留原始事件列表副本。把 frozen_ref.version 和 frozen_events[0].version 同时从 1 改为 999999。crf/contracts/validate.py 第 150–165 行在未传外部记录时直接采用内嵌列表，默认 validate(d) 返回 PASS 并标记 VERIFIED。传入原始事件副本则正确报 FROZEN_EVENT_MISMATCH。内嵌记录只能证明文件内部一致，无法证明该版本存在于登记库。

请区分内部一致性检查与独立事件核验。只有经可信登记库或单独提供的可信事件确认后才标记 VERIFIED。缺少独立依据时保留 UNVERIFIED，仍可拒绝内部矛盾。补充 API 和 CLI 的同步改写、外部冲突、独立匹配及无外部资料回归用例。无需重做已关闭两项。将修复提交和复跑证据写入 HANDOFF.md 后提交复审。
