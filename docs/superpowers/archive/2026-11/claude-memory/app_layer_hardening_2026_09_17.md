---
name: app_layer_hardening_2026_09_17
description: 2026-09-17 应用端六项改造已并入 main(bb98cbe)：裁决单/两段式穷举/判读桥/C18跨渠道/前提卡/状态页；另修票级ERROR无法登记与无方向旗不查词典两个真 bug
metadata: 
  node_type: memory
  type: project
  originSessionId: 1d86b03f-06dd-47bc-818f-25a8aca7b67c
  modified: 2026-09-17T14:00:51.843Z
---

2026-09-17 合并 `bb98cbe`（分支 `feat/adjudication-sheet-and-app-hardening`，7 commit）。
全量 pytest 通过、ruff 干净。六项均由本周实战疼点驱动，**每个模块的 docstring 都写了出生事故**。

| 命令 | 干什么 | 不可忘的纪律 |
|---|---|---|
| `decision-adjudicate` | 裁决单两段式：签发留空单 → 人填 → `--apply` 落文书 | 驳回须附**已登记条名+理由+≥1 可证伪预测**；接受门=这张票不出；单带 ERROR 指纹；**不是门也不放宽门**，仍须 `--user-override` |
| `zucai-candidates --legs-file --audit-top --structure` | 候选贴审计码 | 便宜查表的「零 ERROR」**绝不等于干净票**（看不见票级码）；`--structure 3/3/3` 堵 26127 的缝 |
| `zucai-research-intake` | 研究 JSON → legs-base | 词典外剥离**留痕**不阻断；结构自相矛盾判 ERROR；定义漂移/编码正文相反判 WARN |
| `zucai-premise-card` / `-corrections` | 前提卡与纠正回写 | 只发 store 里有的，其余写「请独立取证」；缺 evidence 的纠正不收 |
| `ops-status` | launchd+OpenClaw+待办一屏 | **每条结局与它的时间证据并排**，拿不到就写「无时间证据」 |

## 顺带修掉的三个真 bug（都不是我原计划里的）

1. **票级 ERROR（C15/C15b/C17）在行权通道里根本无法登记** ——
   `record_user_overrides` 只按 match_no 找登记，票级 finding 直接抛错。
   门挡住是对的，把「知情行权」这条合法出口一并堵死不是设计意图。
   现由 `deviation_registry` 的 `scope="ticket"` 条目承接。26128 S333 的 C17 是首个真实样本。
2. **审计对无方向旗根本不查词典** —— C1/C2 只认 in_lex 的方向性旗，
   而 C6 直吃原始列表，**任何自命名字符串都能逼出全包**，与封闭词典的立法意图相反。
   C0 现已对称覆盖两组旗。
3. `MAX_SEARCH_SPACE` 20 万挡住 26128 真实声明空间（279,936）→ 上调 50 万，
   **上调的是容量不是纪律**，超限仍抛错不静默截断。

## 两条用户裁决（2026-09-17）

- `information_asymmetry` **入无方向旗词典**（此前四期 agent 每期写、每期被丢）。
  入词典后 26128 场3/场8「④判 false 却零旗」的自相矛盾同时消失。
- `Nutmeg-早间复盘对齐`（08:20）连败 5 次（模型 429 全线 fallback 失败）→ **先保持**，不改不停。

## 追加两项（Jun 2026-09-17 批「都做」，已并入 main `8581be3`）

**C14 豁免两个漏洞**（`5434ad3`）。那一行 `dead_faces` 藏了两个：
① **查无先例被当成先例已死** —— agent 把「这个面根本没有同型先例」记成 `dead`，
全量扫描 **7/295 条**如此错标（26124×1 / 26127×4 / 26128×2）。新增状态 `none`。
② **同一面既有 alive 又有 dead 时，旧码凭那条 dead 就给豁免** ——
**这才是 26127 场7 的真凶**（格拉茨平局 2 alive+1 dead，实开 0-0）。修法 `dead_faces -= alive_faces`。
豁免被拒打 INFO 不静默。⛔审计门**不嗅散文**，「读起来像查无先例」的判断在入库桥。

**前提卡「0/140」是我的接线 bug，不是数据缺失**（`ed10f7d`）。
store 实有 **213 支队且全部带 profile_notes**。三处接错：取 `name`/`id` 而非 `board_name`、
没传 competitions、以及**把策展式自由命名的笔记键硬塞进我发明的五个固定字段**
（store 实际用 `coach_system_2026_27`/`squad_spine_2026_27`/`tag:new_gk`…）。
修后 26128 实测 **9/28 支队、95 条笔记**；尤文那条 `coach_system_2026_27` 直接写着
「现任主帅 Luciano Spalletti」——主帅正是我那期错了三个的字段。
卡改为有什么发什么，并分出「别名未命中的队名」（26128 有 19 支，补法＝`decision-alias-propose`）
与「未解析的联赛」两节；无论 store 有无内容，永远印「必须独立核实」清单＝主帅／级别位次／欧战路径。

⚠️教训：**把接线 bug 读成数据缺失**，并据此向用户报了一个假的运维待办。
查「缺数据」之前先查「取数据的那段代码」。

[[legs_audit_gate_2026_08_11]] [[zucai_26127_retro]] [[nutmeg_launchd_state]]
[[engineering_2026_09_11_twelve_item_hardening]]
