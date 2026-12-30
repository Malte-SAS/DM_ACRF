# Phase 1 · 通用布局解析试用版

根目录 PowerShell 执行 `.\layout.ps1`，打开终端显示的本机网址。只使用可信空白 DOCX。输入研究编号，上传、解析，查看采集明细，展开原文核对。编辑前核对受影响的全部场景，填写修改人及原因，下载 Registry 和 QC JSON。运行 `.\phase1.ps1 test` 验证两个入口。

原入口和 snapshot 命令仍使用基础解析器。新版复用原解析器、七表和编辑历史，另存根目录 layout-v1.sqlite，不同步原库。数据库和导出包含原文，按项目权限管理。研究编号、原文件名和 SHA-256 一致时读取上次复核。

## 如何核对

- MATRIX 按首行访视和首列问题生成每个答案，RESULT 处理项目、结果及可选单位。REPEAT 按序号列区分记录，RECORD_INDEX 为空时使用顺序号。复核 UNIT_LINK_REVIEW，重复表仅为单位列左侧相邻字段推断单位。多单位列、合并、嵌套、多段或非规则表退回基础候选，检查 TABLE_REVIEW 和所有 blocks。退回后不能假设一个候选对应一个答案。
- SOURCE_ROW 和 SOURCE_COLUMN 从 1 开始。LOCATION 指向答案段落，LABEL_LOCATION 和 HEADER_LOCATION 指向字段和列标题。SOURCE_PROMPT 在规则表中可以是空白占位。原始文字位于 blocks，扩展字段存入 blocks.context，经 crf.layout.detail 展开到 rows。页码仅估算。
- 分段问题可连接紧随的符号选项。条件仅推断中英文是非分支与相邻问题，单独说明只关联下一项。CONDITION_REVIEW 逐条核对，MISSING_PARENT、UNRESOLVED_INSTRUCTION、UNASSIGNED_PROMPT、BROKEN_CONTEXT 需回看原件。PARSE_CONFIDENCE 是启发式低或中等级，不代表统计概率。
- 同一表单名、章节、字段、类型、单位、选项和条件相同时可共享逻辑点。DUPLICATE 也包含有意重复。误合并保留待审，当前不能在界面拆分。页眉页脚、图片、复杂控件及多层跳题不保证识别。未执行标准映射、提交判定或 PDF 生成。
