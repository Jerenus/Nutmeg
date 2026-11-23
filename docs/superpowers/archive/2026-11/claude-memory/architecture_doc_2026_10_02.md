---
name: architecture_doc_2026_10_02
description: ⭐docs/ARCHITECTURE.md 是现役结构的权威总图（2026-10-02 起）：定位、14+3 定时任务时序、判断层与 rubric、出票审票、RSI 状态机与闭环、Dream/gym、数据对象、全量分析证据链、工程流程、文档地图；10 张 Mermaid 图都经 mmdc 渲染校验
metadata:
  node_type: memory
  type: reference
  originSessionId: 6fc2eb44-ae28-4393-9a17-d6cc69fb5bb7
  modified: 2026-10-02T14:31:17.874Z
---

`docs/ARCHITECTURE.md`（Jun 2026-10-02「保证最终的项目设计和工程过程文档以及结构图……最新最完整」）。CLAUDE.md / AGENTS.md 的工程背景指针已同步指向它；8 月的 Intelligence OS 设计降为历史设计（加了头注），`docs/nutmeg-scheduler-operations.md` 标为部分过时。定时任务表在 `docs/ops/2026-09-20-scheduled-dataflows.md`（2026-10-02 重写）。

**维护规则**：改组件边界、定时任务、对象或流程的提交，同一提交更新 ARCHITECTURE 对应小节与图；新增/退役定时器同时改 `day_runs.JOBS`、ops 文档与 ARCHITECTURE §2。

**图的校验**：`npx -y @mermaid-js/mermaid-cli@11.4.2 -i x.mmd -o x.png -w 1800`（scratchpad 里抽出每个 mermaid 块逐张渲染并看 PNG）。经验：层内没有连线的节点会被竖排，用 `~~~` 隐形连线强制横排；回边会把布局拉乱，改成分支节点或虚线侧边；子图之间用子图级连线（子图内节点连到外面会让子图 direction 失效）；**init 指令里写 fontFamily 会被丢弃并回退成衬线体**，字体只经 mmdc `-c` 配置文件传；为 A4 正文可读，图的 1x 宽度尽量 ≤1200px（16px 字）。

**Word 版（v1.1，2026-10-02）**：`docs/ARCHITECTURE.docx` 由 `python3 scripts/build_architecture_docx.py`（系统 python3，需 python-docx + PyMuPDF、pandoc、npx、LibreOffice）生成：封面、带页码的目录域（LibreOffice 排一遍取页码回填）、页眉页脚、统一表格样式、图例色块。是快照，md 改了要重新生成。全文统一配色 classDef：src 灰 / ing 蓝 / store 靛 / jud 紫 / out 青 / hum 琥珀 / acc 绿 / exp 玫红 / warn 红。

相关：[[positioning_2026_10_01]] [[rubric_judgment_contract_2026_10_02]] [[nutmeg_launchd_state]]


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐docs/ARCHITECTURE.md 现役结构权威总图(2026-10-02)](architecture_doc_2026_10_02.md) — 定位/时序/判断层/审票/RSI/Dream/数据/证据链/工程流程/文档地图；10 张 Mermaid 图经 mmdc 校验；改结构同提交更新它；v1.1 Word 版 docs/ARCHITECTURE.docx 由 scripts/build_architecture_docx.py 生成（init 里的 fontFamily 无效，字体走 mmdc -c）
