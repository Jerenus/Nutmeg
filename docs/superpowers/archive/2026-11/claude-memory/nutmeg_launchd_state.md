---
name: nutmeg-launchd-state
description: "⚠️Nutmeg launchd 现状(2026-10-13 更新):15 个已装载含 decision.web 常驻、10 个多段作业经 nutmeg ops-run 包装记 logs/runs.jsonl；(2026-09-23 原文:十二个已装载(am 08:00/results-backfill 09:30/day.settle 09:45/jczq.research 10:00/rsi.loop 10:45/prep-morning 11:00/day.brief 12:00·14:20·18:35/prep 14:00/prep-revision 18:30/day.broadcast 每10分/rsi.sweep 每时/f2-observe 每15分);decision.close/settle 未装载;plist 单一来源 ops/launchd/"
metadata:
  type: project
---

**2026-09-14 逐个实测后的状态**（`launchctl list` + plist + 日志 mtime 三方核对）：

| Label | 状态 | 最后一次 | 备注 |
|---|---|---|---|
| `com.nutmeg.decision.am` | ✅ 加载，08:00 | **2026-09-14 08:00 `NUTMEG_OK`** | err 日志满是 API-Football 429——am 链仍用旧源，未切 titan007 |
| `com.nutmeg.zucai.prep-morning` | ✅ 加载，11:00 | 2026-09-14 装 | 补 RUNBOOK B0 缺口 |
| `com.nutmeg.zucai.prep` | ✅ 加载，14:00 | 2026-09-14 14:00 | |
| `com.nutmeg.zucai.prep-revision` | ✅ 加载，18:30 | 2026-09-13 18:30 | |
| `com.nutmeg.zucai.f2-observe` | ✅ 加载，08:00-23:45 每 15 分 | 2026-09-14 装 | 因子 2 前瞻观察仪，**非决策**，见下 |
| ~~`com.nutmeg.decision.close`~~ | ⛔已移除 | 2026-08-13 19:00 **失败** | 死因是真 bug（见下），备份 `docs/ops/retired-launchd/` |
| ~~`com.nutmeg.decision.settle`~~ | ⛔已移除 | 2026-07-21 08:10 | 同上 |

⭐**修正旧记忆**：此前记作「am/close/settle 三个全硬禁用」——**对 am 是错的**，
它在 08-12 之后某时被复启，且每天正常跑出 `NUTMEG_OK`。close 也曾复启过
（最后一次是 08-13 19:00，不是 07-20），失败后被卸载。**别照记忆假设调度状态，先 `launchctl list`。**

## ✅`decision.close` 的死因已修（2026-09-14）

```
by_bucket.setdefault(str(leg.get("bucket") or ""), []).append(leg)
AttributeError: 'str' object has no attribute 'get'
```

**根因**：`run_express` / `run_decision_express_v2` 都 `json.loads(...)` 后**直接喂进
`compose_tickets`、零形状校验**。喂进 **dict**（票面结构 `{"issue":…,"legs":{场号:…}}`，
即 `decision-audit-legs` 的输入）时，**迭代 dict 得到的是字符串键** → `leg.get` 炸。
`decision-audit-legs` 对反向错配早有具名拒绝 `missing_audit_metadata`，**对称的一半一直缺着**。
✅已在 `compose_tickets` 入口加具名形状闸（TDD 3 测试）：dict 输入指路 `decision-audit-legs`，
数组混入非 dict 报**第几条腿**。

## ✅RUNBOOK B0 的 11:00 早刷新已补上定时器（2026-09-14）

`zucai-prep --slot morning`（2026-09-11 立法）此前只有 afternoon/revision 两个 agent，
morning 全靠手动，**立法后只跑出过 26123 一次**。26122 的出生事故正是「14:00 才首次刷新，
8 场判读建立在前一日体彩 HAD 上」。现已装 `com.nutmeg.zucai.prep-morning`。
⚠️装好后**没有手动触发过**——它带 `--dispatch-telegram`，试跑会推真消息；
首次真实验证在下一个有售期次的 11:00。

## f2-observe（候选因子观察仪，非决策）

`scripts/zucai_f2_observe.py auto`：自己扫 `*-issue.json` 找最近的未开赛期次，
距最早开球 **12-45 分钟**才动手（下界避开泄漏闸、上界保证拿到终盘线），
窗宽 33 分 > 15 分节拍 → 必命中一次；不在窗口 <1s 退出。已登记过则跳过。
⛔**不写 legs、不进 prep、不被 B0-B10 任何一步引用**——候选档因子不影响票面靠「没有调用边」保证。

## Telegram 推送纪律（2026-09-14 用户反馈「一直推送无效信息」后重做）

实测 49 条历史推送：**无期心跳 20 条＝41% 纯噪音**；「判读待主循环」29/29 是常量；
「强锚候选 N」就是 top1≥70 计数（闭环已证本体是价格重述）；「位移超门槛」推的是
闭环实测**零价值**的晚盘位移（BSS −0.07%，RUNBOOK B8 已降为事实核对）。

改法（`prep_message` / `no_issue_message` / `should_push`，TDD 11 测试）：
- **无期日静默**；静默失败的可见性改由 `prep-liveness.json` + `NO_ISSUE_ALERT_DAYS=7` 承担
  （原「每天推心跳才能区分死活」的理由是真的，但**没人会注意到一条没来的消息**）
- 正文只留**需要动作或属异常**的：⛔分歧闸拦截（26125 场1 救命那条）、混合 prior 覆盖、
  丢欧赔锚、体彩未对齐、位移
- **revision(18:30) 只在跨 slot 异动时响**：未对齐/丢锚是板面静态属性（14:00 已报），
  分歧闸也要**状态变了**才算新消息
- 探测失败 / 抓取失败**照推**——那是真异常

⚠️`heartbeat_line` 仍写满日志（对日志「不说话≠死了」成立），只有 Telegram 走过滤。

## ⭐OpenClaw 才是 Nutmeg 的主调度器（2026-09-15 实测）

**`~/.openclaw/SCHEDULER-ROSTER.md` 是错的**（说 7 个，实际 11 个；还把已死的 launchd
close/settle 列为在跑）。活的任务定义在 **`~/.openclaw/state/openclaw.sqlite` 的
`cron_jobs` 表**（`~/.openclaw/cron/` 下全是 `.migrated` 旧文件，openclaw.json 的
`cron` 键只有 maxConcurrentRuns）。官方 CLI：`openclaw cron list/enable/disable/get/runs`。
⚠️`cron list` **只列启用中的**，看禁用的要查库。

在跑：08:00 AM数据入库 · 08:10 昨日结算(`decision-settle --no-dry-run`) · 12:30 D1D2补结算 ·
17:15 临场数据刷新(**又一次 `run-strict --stage am`**) · 18:20 每日最终决策 ·
18:40 最终决策受限补跑 · 19:00 收盘(`run-strict --stage close`) ·
18:50 收盘前闸门 + 19:10 收盘交付确认（2026-09-15 重新启用）。

⭐**launchd 的 close/settle/am 与 OpenClaw 的同名任务是重复的**：close 19:00、settle 08:10
时刻完全相同，am 则是 08:00 与 17:15 各跑一次（`bold_odds.json` 天天是 17:15 的，因为
08:00 那次 titan007 板面还没铺开）。**恢复 launchd 副本 = 重复出票、重复推 Telegram。**

⭐**18:20「每日最终决策」是判读阶段的真正 owner**：自己做判断、写 `legs.json`、
**自己跑 `decision-audit-legs` 硬门**、写 frozen handoff、**自己跑 `validate-preclose`**；
限制「最多 5 场候选 / 最多 20 次工具调用 / 证据不足直接空仓」。实证在真判读
（12/14 天 frozen handoff，`explicit_empty_reason` 逐日不同、点名比赛、引用具名规则）。

**两个禁用任务的裁定（2026-09-15）**：
- ⛔**17:30 暂定判读讨论 = 不延续**。死于 `Context overflow`（33 次运行里反复出现），
  且职能已被 18:20 接管且更严。18:20 的 payload 写满反溢出约束＝针对这次失败的重设计。
  恢复它 = 判读重复 + 每天多一条推送 + 同样的溢出死法
- ✅**08:20 早间复盘对齐 = 死因已消失**。33 次全部 `status=ok`，它死于**内容**不是错误：
  连续 5 天推同一句「`scheduler-context.json` 不存在，无法核验」。根因是八月 am 被禁用
  → 08:20 时该文件不存在。现在 am 每天 08:00 跑且近 8 天 8/8 成功，输入在它之前 20 分钟
  就位。⚠️但它每天推一条 Telegram，启用前需权衡

## How to apply

- 跑 SOP 前先 `launchctl list | grep nutmeg` 核实，**不要照本记忆或 SOP 文字假设**
- 当日 `.nutmeg-data/jczq/daily/<date>/sporttery_markets.json` 不存在 = 自动化没跑，手动补
- 复启已退役的：`cp docs/ops/retired-launchd/<label>.plist ~/Library/LaunchAgents/ && launchctl load …`；
  若曾被 `launchctl disable` 过还需先 `launchctl enable gui/$(id -u)/<label>`
- ⛔**未经用户确认不要自行 enable/load 任何会推送 Telegram 或动资金的 agent**

用户 crontab 的 8 条属于 `/Users/jz71/pst-reveal`（另一交易项目），
`com.jz.pst.*` 共 24 个 LaunchAgent 同属该项目，**全部与 Nutmeg 无关，勿动**。
相关 [[jczq_m2_cutover_decision_ontology_live]] [[zucai_discovery_loop]]

**2026-09-22 更新：** 新增 `com.nutmeg.rsi.loop`（10:45，`nutmeg rsi loop`，Jun 授权装载），现共 8 个在跑：decision.am / jczq.results-backfill / rsi.sweep / rsi.loop / zucai.prep-morning / zucai.prep / zucai.prep-revision / zucai.f2-observe。plist 源在 `ops/launchd/`。

**2026-09-29 更新：** 新增 `com.nutmeg.day.dream`（20:30，`nutmeg day run --job dream` → `discovery nightly`，常设批准至 2026-10-31，Jun 2026-09-28 授权装载），现 14 个已装载。运行页（`day_runs.JOBS`）要求每个 plist 登记证据来源，新增 plist 必须同步登记，否则 `test_decision_web_runs` 挂。装载当时 `decision.am`=1、`jczq.research`=1、`jczq.results-backfill`=2 的上次退出码非 0（未查）。

**2026-09-30 更新（执行链追补，`11dbda4`）：** `decision.am` 08:00 失败后同一进程 sleep 1800 重试一次；`jczq.research` 10:00 先 `decision-am` 刷板再研究；`jczq.results-backfill` 09:30+**15:30**、`day.settle` 09:45+**15:45** 各跑两次；`day run --job results` 回看 3 天补缺并逐日 `retro encode`。14 个已装载，全部与 `ops/launchd/` 字节一致。

**2026-10-02 新增 `com.nutmeg.account.month`**（Jun「加一个定时器」）：每月 1 日 16:10 `nutmeg account month --previous --write`，打 NUTMEG_OK/FAILED 标记；已 bootstrap 装载。状态页（`day_ops.launchd_rows` / `ops_status`）改为按排程判久未更新：月度 32 天、周度 8 天、其余 2 天。同日修：Dream 夜录与深研链在空盘日不再崩溃（记为跳过）。

**2026-10-02 晚**：`zucai.f2-observe` 已 bootout 并从 LaunchAgents 与 `ops/launchd/` 删除（F2/F1c `rsi deploy --retire`，退役现在会把义务置 retired）→ launchd **14 个**。早盘入板与 OpenClaw 17:15 临场刷板在体彩列表完全为空时记 `NUTMEG_OK … empty_board`。截止播报改为只提醒「足彩停售前未登记」「竞彩预审过未登记」（每次现算，`betslip preview` 记 previews.jsonl）。

- 2026-10-04：`day.dream` 已卸载并删除 plist（Dream 退役，规则 v3 改由 gym 回放），现 13 个。见 [[overdesign-audit-2026-10-03]]。

- 2026-10-05 噪音修复：`decision.am`/OpenClaw 17:15 把「0 在售 / N 未开售」当合法空盘；`jczq.results-backfill` 的 STALE 只按 3 天前仍未封存的「有赛」板面日算（国庆空窗不再退 2）。状态页的红灯要等下一次定时运行才消（它读 launchd 记下的上次退出码）。

- 2026-10-06：launchd 下 `claude -p` 的登录与主循环会话**相互独立**——会话里的 shell 带 `CLAUDE_CODE_CHILD_SESSION=1`，借会话认证能调通，**不能**证明定时任务能用。复验方法：`launchctl submit -l com.nutmeg.tmp.authcheck -o <out> -e <err> -- /bin/zsh -lc '…claude -p…'`，**看完立刻 `launchctl remove`**（submit 的作业退出后会被反复拉起）。在会话里跑深研还会继承 `CLAUDE_EFFORT=xhigh`，10-06 那次 12 场每场都用了 2 次（推测第一次撞到 12 轮上限）。同日修了 11:00 足彩备料「已截止、下一期未开售」被误报为探测失败的问题（`46eea00`）。
- 2026-10-06 下午：定时任务里的 `claude -p` 改用长期 token（`a73114a`）。token 放在 `~/.config/nutmeg/claude-oauth-token`（权限 600，在仓库外，由 Jun 自己用 `claude setup-token` 生成，约一年有效），`claude_models.claude_env()` 读这个文件注入 `CLAUDE_CODE_OAUTH_TOKEN`。自检用 `uv run nutmeg claude-auth-check`，必须在 launchd 环境里跑才算数。token 不进聊天、不进 git。
- 2026-10-06 14:23：长期 token 已就位，launchd 复验 `claude-auth-check` 结果为 ok（来源 token 文件）。经验记两条：① `claude setup-token` 走「手动回填验证码」流程，授权可以在任意已登录的设备上点（手机也行），验证码只能配合发起授权的那个进程用，进程超时或被杀就作废；② 往 Ink 界面里喂验证码时，文本和回车要分两次写，否则回车会被当成粘贴内容；从输出里提取 token 时要防止把后面紧挨的提示文字（如 "Store"）拼进去，正常的 token 以 `AA` 结尾，108 个字符。
- 2026-10-07：深研首轮轮数从 12 提到 24，重试从 24 提到 36（`b52eeea`）。原因：10-06 起 18/18 场首轮都撞 12 轮上限、靠 24 轮重试才成，研究额度消耗翻倍（40 次/日只够 20 场）。研究本身正常，有 2026-10 的网页来源。真正原因没查实，可能是 CLI 升级到 2.1.291。如果之后大量场次撞 24 轮上限再查。另外：周三/周四这类板面 11:00 才开售、当天又没有足彩截止的日子，下一次自动入板要等 17:15；要不要给 `jczq.research` 加 11:20 一次运行，等 Jun 定。

**2026-10-08 更新（第二轮瘦身）：** `jczq.research` 末步由 `research intake --write` + `jczq-build-reads` 改为一次 `research refresh`（此前一轮入库跑 3 次）；已 cp 到 ~/Library/LaunchAgents 并 unload/load，与 `ops/launchd/` 字节一致。现 13 个已装载。

**2026-10-13 更新（运维体检修复）：** ① 10 份多段 plist（settle / brief / verdict / research / loop / sweep / backfill / prep ×3）改为 `/bin/zsh -lc "cd … && uv run nutmeg ops-run <label> '<段1>' '<段2>'"`，每段退出码/时间戳记 `.nutmeg-data/logs/runs.jsonl`，末行 `NUTMEG_OK/FAILED <label> <ts>`；`ops-status` 作业行下列失败段。② 新增 `com.nutmeg.decision.web`（KeepAlive，:8787）；10-08 起手工跑在 :8791 的旧进程已杀。现 **15 个**已装载（14 定时 + 1 常驻），全部与 `ops/launchd/` 字节一致。③ plist 里 `&&` 必须写成 `&amp;&amp;`，否则 plistlib 解析失败、状态页静默少一行（launchctl 本身却能装）。④ 改 plist 后要 `cp` 到 ~/Library/LaunchAgents 再 `launchctl bootout gui/$(id -u)/<label>` + `bootstrap gui/$(id -u) <plist>`；`launchctl kickstart gui/$(id -u)/<label>` 可立即试跑一次。

2026-10-26：加 `com.nutmeg.zucai.lineups`（StartInterval 900，ops-run 包装，`nutmeg zucai-lineup-watch`，无票/无窗口内开球场 0.4 s 退出不打网）→ 共 17 个 plist 全部装载（含 decision.web）。day.settle 09:45 未封存日改 exit 0 waiting_backfill；rsi.sweep 对已结案实验义务不再报红。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⚠️launchd 现状(2026-10-13)](nutmeg_launchd_state.md) — 现 17 个(10-25 加 jczq.research-pm 16:30；10-26 加 zucai.lineups 每 15 分)(含 decision.web 常驻 :8787)；10 份多段作业经 `ops-run` 包装记 runs.jsonl；plist `&&` 要转义；2026-10-04 卸载 day.dream；2026-10-02 新增 account.month(每月1日16:10 出上月账)、退役 zucai.f2-observe；2026-09-30 am重试/研究前刷板/backfill+settle各二跑(15:30/15:45)；2026-09-29 新增 day.dream(20:30,常设批准至10-31)；2026-09-27 新增 day.verdict(12:30/18:45)；十二个已装载(含 day.settle 09:45/jczq.research 10:00/day.brief ×3/day.broadcast 每10分)；decision.close/settle 未装载；plist 单一来源 ops/launchd/；别照记忆假设先 launchctl list

## 2026-11-13：装载/安装要 Jun 自己跑

会话里执行 `cp … ~/Library/LaunchAgents/` 加 `launchctl load/unload` 第一次被权限分类器拒绝，
Jun 明确说「你直接动手」之后再试通过了（`launchctl kickstart` 一直可以）。没有他当次的明确要求别装。
当晚状态：`zucai.lineups` 已装进 `~/Library/LaunchAgents` 并从那里装载；`decision.lanip` 的定义
已删（内网域名没配，巡检是空转）。`nutmeg ops-status` 的「仓里有定义、未安装」一节会列出这类。
