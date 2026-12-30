---
name: clinical-crf-to-cdisc
description: 用于将空白 Word CRF（DOCX）解析为临床数据点 Registry，核查重复访视、字段遗漏和原文追溯，或复核 SQLite 修订记录。仅限第一阶段，不执行 CDISC 映射或生成申报文件。
---

## 输入与保护

使用研究编号和原始 DOCX。仅在本地读取字节，禁用对原件的保存操作。保留原文件名及 SHA-256，输出使用独立目录和未占用的文件名。缺少研究编号时向用户核实，勿跨研究合并。

## 操作

1. 在本目录按 README.md 准备 Python 环境。交互复核运行 python -m streamlit run app.py --server.address 127.0.0.1。批处理调用 crf.parser.parse(data, filename, study)，通过 crf.storage.connect、save、load 取得持久化版本。
2. 检查 Registry.blocks 与 occurrences。沿 LOCATION 和 linked 回到 word/document.xml，对照表单、访视、合并范围及选项。将页码作为估算值。逐表比较原文与候选数，单独记录图片、复杂控件、页眉页脚和无法解释的行。
3. 运行 crf.qc.report。按 DP_ID 汇总重复，检查同名异义。编辑会影响全部关联场景，未确认时保留待审。仅按用户明确的修订通过 storage.edit 记录修改人及理由。禁止推断变量或提交状态。
4. 导出 Registry JSON（含 rows、原文块、版本及历史）和 QC JSON。报告文件指纹、逻辑点数、采集次数、各问题数量及未解决风险。解析异常时报告文件和错误，勿用空结果替代。后续交付只能读取同一已复核版本。
