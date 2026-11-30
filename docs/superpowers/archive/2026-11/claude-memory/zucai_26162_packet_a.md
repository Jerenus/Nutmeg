---
name: zucai-26162-packet-a
description: 26162 分析包 V1 指针(11-07 16:50 提前 28 小时·周日英德意西 14 场·停售 11-08 21:30)·冷板无胆 nA0/nB1/nb3/nC9/nD1·许可单 0→机器默认空仓·⛔刹车档(空仓期不打断)·字典 W2 ¥256 7.82%(单 13、6 未许可)·替代 W2·4全 ¥384 10.23%·前提纠正 28 条命令读不到
metadata:
  node_type: memory
  type: project
  originSessionId: 2fb14c7b-6535-417a-a8b0-10a1de980069
  modified: 2026-11-07T08:51:20.436Z
---

报告页 https://claude.ai/artifact/TGvXoMrijmri86wqvqEzeN（slug d4c6c05a-13a5-45ff-b706-25d1b73d80a3，版本以 get_artifact 为准）；落盘 `.nutmeg-data/zucai/26162-packet.md/.json/.html`，`load_packet` errors=[]。生成脚本在会话 scratchpad（rows162.py 数据源 → build162.py → md2html.py，head 从 26161 head161.html 改期号）。

- **流程**：`zucai-prep --slot morning --issue 26162` 首抓对端断连、重试成功 → 场 4/12/14 别名缺口（曼彻斯特联/社会/马竞技）补进 `nutmeg/data/jczq_club_team_aliases.json`、`decision-alias-propose --issue 26162 --apply` 补巴列卡、`--no-fetch` 重算 → 14/14 对齐、足彩独有 0（纠正账 C-dfddae8a；两文件**未提交**）→ `env -u CLAUDE_EFFORT NUTMEG_MODEL_RESEARCH=opus research run --day 2026-11-08 --budget 14 --concurrency 5`（重叠场优先排序，正好只跑 14 场，10 分钟 14/14 收敛；竞彩板其余 16 场留给 11-08 10:00 定时）。
- **许可**：13 B 2/6、1 b 3/6、6 b 3/6、7 b 4/6。7 的 ① 是我改的：研究「近两个主场都 3-0」，样本 12 场零封只这两场、失 22 → ✗；宽读 5/6 也只是 W1·单7 ¥512 超刹车帽，默认不变。零封数用 `decision-samples-v1.jsonl` 按中文队名正则逐队数（只覆盖上过板的比赛）。
- **刹车口径（我在本会话先说错过）**：`bankroll.issue_brake` 看「本期之前**有下注**的最近两期都全灭」，空仓期不打断。26159、26160 全灭 → 26161、26162、26163 都在刹车档，直到某期买了且有派奖。
- **结构**：未价两场 12 皇社 Soler 新冠、14 巴萨 Rodri（弱方+平 开→今 −4.5/−1.5），都 C 档默认双；14 `overpriced` 全板唯一。§1d 跳出 1 +10、3 +24、7 +12；§1e 2/5/8/12 同落「C·pass·锚方·价内·真实」（近七期 14 场死 8）。§1g 平局期望 3.26、最高 8 热那亚-米兰 27.0%。19 支球队 11-03–05 踢过欧战。PM ≥$20k 4 场，11 尤文单笔 $9.6k 买尤文不胜（形状像富勒姆型但不是）。
- **待办**：售日 11:00 复核三件（档位：13 在 B 线 +0.8、11 在 C 线 +0.1）；21:00 看 1/2/3/8/9 首发（1 的 ④ 可解到 4/6）；26161 结束后重判刹车；Jun 草案走 §3 桥 → `26162-B1 --trial`；赛后 retro。**前提纠正 28 条在 `jczq/daily/2026-11-08/research-周日0xx.json`，`zucai-premise-corrections` 只读 `zucai/<期>-research-m*.json`，会报「没有」——全在竞彩侧的期次纠正会静默丢失，代码未修。**

**Why:** 售日复核、桥与复盘都回到同一页更新；刹车口径与前提纠正缺口都是不读代码就会说错/漏掉的点。
**How to apply:** 更新报告用 `publish_files` 带 slug 与 base_version（先 get_artifact）；改包前先 diff 防并行会话手改，见 [[feedback-packet-rebuild-concurrent-edit]]。见 [[zucai-26161-packet-a]] [[zucai-26160-retro]] [[research-run-nested-session-pitfall]] [[feedback-license-q4-no-silent-tick]]。

**11-08 14:10 实票已登记（Jun 截图，「今天不考虑上限」＝行权覆盖刹车）**：26162-T1 胜负彩 ¥256 P 0.03% `1·0 2·3 3·0 4·31 5·31 6·31 7·3 8·1 9·30 10·3 11·30 12·31 13·3 14·10`；26162-T2 任九 ¥512 P≈7.2% `1·10 2·30 4·31 6·31 7·3 9·30 10·30 13·31 14·10`（V2：共享裸单 7·3、共享排除面 7开10 41%、4开0 31%）；竞彩 20261108-J1 四场平 2/3/4串 ×5 ¥110、J2 5串1 ×10 ¥80（V1 0.23）、J3 让球 5串1 ×50 ¥100（V1 0.48）。全部未带偏离理由，竞彩方案号待补。桥前版本的场 6 共享单已改成双，但共享单换到了 7。
