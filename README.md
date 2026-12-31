# DM_ACRF 开发总计划

基线为 7b60e10。当前为规划版，保留现有例外审核产品。下表点击进入对应分支，分支首页是给人和 AI 共读的任务书。

## 推进顺序

- 第一批 01–03，先保护既有能力，再让中文审核界面和数据契约并行。
- 第二批 04–08，按依赖开展文档解析、历史标注与标准资料治理。跨版只借鉴，不能照搬。
- 第三批 09–13，从已确认的采集设计生成标准化 Word、Unique CRF、EDC 建库规格并核对实际源变量。
- 第四批 14–18，以同一冻结映射生成编程规格和标注，核对最终 XPT，再生成并验证 Define.xml。
- 第五批 19–20，独立 QC、UAT 和受控发布。每批通过验收后才推进依赖项。

## 房间目录

|编号|任务入口|依赖|验收重点|
|---|---|---|---|
|01|[基线回归与数据隔离](https://github.com/Malte-SAS/DM_ACRF/tree/room/01-baseline)|无|原有49项逐项记录；并行跑两个模拟研究，确认不共享数据库或改写原件|
|02|[中文业务问题审核界面](https://github.com/Malte-SAS/DM_ACRF/tree/room/02-review-ui)|01|UAT-01 两份样例仅两条体重待判断；暂缓仍待审；无技术字段也能完成操作|
|03|[统一数据点与来源契约](https://github.com/Malte-SAS/DM_ACRF/tree/room/03-registry)|01|同字段跨访视保留两条来源；旧快照可读；空映射不等于不提交|
|04|[DOC 与 DOCX 只读导入](https://github.com/Malte-SAS/DM_ACRF/tree/room/04-word)|03|模拟 DOC、DOCX、损坏文件和缺少转换器均有明确结果；原件哈希不变|
|05|[空白 PDF 版面提取](https://github.com/Malte-SAS/DM_ACRF/tree/room/05-pdf)|03|旋转页坐标可回投；跨页表格可追踪；无文字页不得静默通过|
|06|[历史 aCRF 标注读取](https://github.com/Malte-SAS/DM_ACRF/tree/room/06-annotations)|05|模拟标注逐项对账；保留未关联批注；历史决定不自动套用|
|07|[跨版本表单对齐](https://github.com/Malte-SAS/DM_ACRF/tree/room/07-alignment)|04、05、06|模拟插页、重命名和歧义；不得按页号强配；不一致版本禁止直接复制标注|
|08|[标准资料与版本隔离](https://github.com/Malte-SAS/DM_ACRF/tree/room/08-standards)|03|旧版 Pilot 只作参考；错版规则被阻止；未授权正文不进入仓库|
|09|[CDASH 采集标准化](https://github.com/Malte-SAS/DM_ACRF/tree/room/09-cdash)|04、08|有依据才出候选；无依据进入例外；不擅改临床含义|
|10|[标准化 Word CRF](https://github.com/Malte-SAS/DM_ACRF/tree/room/10-cdash-word)|09|标题、合并单元格、页眉页脚和分页有对照；原件保持只读|
|11|[Unique CRF 数据字典](https://github.com/Malte-SAS/DM_ACRF/tree/room/11-unique)|03、09|跨访视去重不丢场景；同名异义保留；导出数量与冻结快照一致|
|12|[EDC 建库规格书](https://github.com/Malte-SAS/DM_ACRF/tree/room/12-edc)|09、11|重复组、部分日期、条件必填有案例；缺失长度和编码待确认；不绑定单一厂商|
|13|[EDC 源变量对账](https://github.com/Malte-SAS/DM_ACRF/tree/room/13-source)|12|缺列、多列、同名异表、类型冲突均列出；禁用虚构源变量|
|14|[SDTM 映射与审核](https://github.com/Malte-SAS/DM_ACRF/tree/room/14-mapping)|07、08、13|模拟 AE、VS、LB；域选择、非标准、衍生、NOT SUBMITTED 必须留人工决策；矛盾条件阻断|
|15|[SDTM 编程规格书](https://github.com/Malte-SAS/DM_ACRF/tree/room/15-programming)|14|程序员可据实例重建转换；未定义逻辑不填猜测；逐项反查来源|
|16|[制作可编辑 aCRF](https://github.com/Malte-SAS/DM_ACRF/tree/room/16-acrf)|05、07、14|原文与页面尺寸不变；批注可读回；遮挡越界可检出；版本不一致不放行|
|17|[最终 SDTM 数据集对账](https://github.com/Malte-SAS/DM_ACRF/tree/room/17-xpt)|15|测试少列、错长及缺数据集；对账结果不包含受试者行；缺最终数据不声称可递交|
|18|[正式 Define.xml 生成与验证](https://github.com/Malte-SAS/DM_ACRF/tree/room/18-define)|08、15、16、17|独立读取 XML，校验 schema、OID 引用、页码与 XPT 一致性；缺验证资源仅可标草稿|
|19|[跨交付物独立 QC](https://github.com/Malte-SAS/DM_ACRF/tree/room/19-cross-qc)|10、11、12、14、15、16、17、18|故意注入漏标、错页、旧版本及变量错名，逐一检出并输出中文 QC Excel|
|20|[端到端 UAT 与发布](https://github.com/Malte-SAS/DM_ACRF/tree/room/20-release)|02、19|干净环境运行所有回归；分别演练完整、缺资料、版本冲突；人工签收后才能标记发布|

## 隔离与集成

main 保存通过验收的产品。plan/roadmap 存总计划。room/NN-name 各自从总计划建立，互不继承兄弟分支。每个房间在 tasks/NN/README.md 留有同版任务书。打开任务时用独立检出目录，禁止在主工作目录直接来回切换分支。

阶段依赖表示产品提交已通过验收，不能只看分支是否存在。计划提交不并入产品。只将审核过的产品提交按依赖顺序挑入集成分支，复跑基线测试后通过 PR 接入 main。已验收版本保留 SHA，发现缺陷另建修复提交。
