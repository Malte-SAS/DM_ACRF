# Room04 首次独立技术审核

2026-12-31，Codex。room/04-word 提交 a0ab387a63dc31a04ab8a992bb6faf97db124cee，基线 dc1a001。退回整改，未正式签收。上游 Room03 ff91226 已技术签收。首次审核，无旧报告归档。交接中“第一批集成签收”请更正为复审通过，正式签收另计。

## 独立验证

在交付快照根目录加载项目 .deps，默认临时目录权限不足，改用独立目录运行 python -B -m pytest -q --basetemp=.review04tmp，见 [104 项全部通过](regression.log)。04-B 已见交付的真实转换差异材料，本轮未单独复跑真实 Word COM 转换，保留待验证。

## R04-01 · 04-A 与 04-C 损坏文件误报缺少转换器

将 [repro.py](repro.py) 放到快照根目录，执行 python -B repro.py，见[实测](repro.log)。模拟无转换器时，仅含 D0CF11E0A1B11AE1 的八字节文件被识别为 DOC，返回 MISSING_CONVERTER。普通损坏数据返回 CORRUPT_FILE，另造的 DOCX 改名为 .doc 后成功。两例失败均无 registry。

crf/import_word/detect.py 仅凭 OLE 签名认定 DOC，导致用户对已截断原件误排查转换环境。请在调用转换器前验证容器及 Word 文档结构，补充截断、非 Word OLE、正常 DOC 用例。有无转换器时截断件均应返回 CORRUPT_FILE，不调用转换器、不产生成功记录，合法 DOC 缺转换器仍应返回 MISSING_CONVERTER。保持原件摘要不变，复跑全量及真实转换，在执行分支 tasks/04/HANDOFF.md 按缺陷号记录修复 SHA、命令、结果和证据后提交复审。
