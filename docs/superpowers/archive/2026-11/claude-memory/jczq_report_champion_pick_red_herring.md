---
name: jczq_report_champion_pick_red_herring
description: "jczq-report 跑出 \"predictions 校验失败: champion_pick 必须含 team\" 是无害红鲱鱼,别误判为落库坏了"
metadata: 
  node_type: memory
  type: project
  originSessionId: 12f61e2a-6868-480d-a6d2-c63ac3fbc65b
---

跑 `nutmeg jczq-report --date today --dispatch-telegram --no-dry-run` 时常打印
`predictions 校验失败: ['champion_pick 必须含 team']`——**即使盘上 predictions.json 完全合法**
（独立调 `validate_predictions_payload` 与 `load_predictions(daily)` 都返回 OK / 非 None）。

这条日志来自报告内部一个**自动兜底生成 predictions 的尝试**（与读你写的文件无关），不影响最终结果：
report_data 仍正常 `load_predictions(daily)` 读你的文件，最终 `wc-daily-report.pdf` 会正确反映
你的判定（逐场 verdict、冠军 pick、评判员单关）。

**判断标准：看 PDF 内容，不看这条日志。** 2026-06-30 实证：日志报错但 PDF 完整含 Claude 判读
（法/瑞主胜3-1、冠军阿根廷、078单关@1.6 ¥15），Telegram dispatch: sent。

附带：① jczq-report CLI **不自己读 .env**，推送前需把 `NUTMEG_TELEGRAM_BOT_TOKEN` /
`NUTMEG_TELEGRAM_ALLOWED_CHAT_IDS` 注入进程（`set -a && source .env && set +a` 再跑）。
② heredoc 里 `load_dotenv()` 会因帧回溯 AssertionError，要显式
`load_dotenv(dotenv_path="/Users/jz71/Projects/Nutmeg/.env")`。

关联：[[wc2026_worldcup_layer]] · [[jczq_mixed_bet_judge_process]]
