---
name: decision-web-product-surface
description: decision-web 产品形态第 0–10 阶段已全部上线（2026-11-02）；手机走校园网+密码；应答员/截图登记/收件箱/纠正账的入口与成本
metadata:
  node_type: memory
  type: project
  originSessionId: dcbae17c-883a-47bb-b14b-91fc7030bc0c
  modified: 2026-11-02T02:47:35.339Z
---

decision-web（launchd `com.nutmeg.decision.web`，`<IP>:8787`）是 Jun 日常操作的应用端；计划与逐阶段「已做」记录在
`docs/superpowers/plans/2026-10-27-product-surface-decision-web.md`，结构表在 ARCHITECTURE「decision-web」行。

- 内网域名**已暂停（2026-11-02 Jun：先保证本机可访问）**，`.env` 回到 `lan:8787`、`decision.lanip` 未装载；Cloudflare 那条记录当时仍是代理（橙云/隧道主机名）没生效。原设计（不上公网、不开隧道）：`http://nutmeg.example.com:8787/day`，Cloudflare DNS A 记录 `nutmeg` → Mac 校园网 IP（仅 DNS），`.env` `NUTMEG_DECISION_WEB_URL=lan:8787@nutmeg.example.com`；launchd `decision.lanip` 每 10 分钟比对、IP 变了推 Telegram。海外服务器 <IP> 是 psteam 生产机（cloudflared 隧道 + 3 容器），体彩接口从那里 567，**不要把 Nutmeg 部署过去**。
- 加固 0182042a：转发头请求一律过密码门、全局登录闸、安全头、问答 40/日、截图 30/日、.env 600。
- 访问：Mac 本机 `http://<IP>:8787/day`；手机连学校 VPN 进校园网 → `http://<Mac 当下 IP>:8787/day`（2026-10-30→11-02 一直是 <IP>，动态地址池可能变），非本机先过密码页（`.env` 的 `NUTMEG_DECISION_WEB_PASSWORD`，绝不在聊天里复述）。Tailscale 方案因 iOS 单 VPN 暂停（2026-10-30 Jun）。
- 第 10 阶段（10-30→11-02）：实质余量一处算（`bankroll.with_pending`）/ 纠正账 `/corrections` / 待签收件箱 `/inbox` / 应答员（各页「问」，`claude -p` 仓根只读、.env 拒读实测，sonnet 一问约 $0.40）/ 截图登记（期页传 500 截图，读格+底部对账才放行，一张约 $0.21）/ 手机底栏 + 今天页「等你处理」。
- 会话侧规矩：纠正一律 `nutmeg correction add`、要 Jun 签的一律 `nutmeg inbox propose`、Jun 发截图优先让他走期页截图登记（RUNBOOK 已写）。竞彩截图登记未做。

**Why:** Jun 要求「整个过程有机会在应用端完成」（2026-10-30）；对话中的追问、纠正、提案此前散在聊天与记忆里反复被问。
**How to apply:** 新功能落到这套页面与账本上，不另起口子；改界面前读计划文件与画布 StZn5UR5pyiU7acHBGHpxo。见 [[positioning-2026-10-01]]、[[git-staging-explicit-paths]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐decision-web 应用端第 0–10 阶段全上线(2026-11-02)·手机连学校 VPN→http://<Mac IP>:8787/day+密码·问/截图登记/待签/纠正账/底栏](decision_web_product_surface.md) — 纠正→correction add、要签→inbox propose、截图→期页截图登记；竞彩截图未做
