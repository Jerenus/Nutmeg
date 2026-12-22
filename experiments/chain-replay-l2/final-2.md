# {issue} 终审（第二步：T5–T7 与定稿）

T1–T4 已落盘。目录里新放了三份材料：`材料/第二读.md` 与 `材料/第二读.json`（独立第二读）、`材料/反方.md`（独立反方复核原件）、`材料/机械冲突.json`（按你刚写的 T1–T4 重扫的机械冲突）。

接着照 SOP 做：
- T5 人裁清单 `conflicts`：机械冲突每条都要有（`key` 照抄），两读不同的每一格（`key` 写 `r:<场>`，`kind` 写「两读不同」，`source` 写「模型」），反方每一条（`key` 写 `adv:<序号>`，`source` 写「反方」），加你自己扫出的（`key` 写 `x:<序号>`）。
- T6 胜负彩定稿 `sfc`、T7 任九定稿 `renjiu`（含 `dict_nine`，取旁车 `main_shape` 的九场）。
- 回到 T3 补 `doubles` 与 `cut_order`；「无具体」且还在票面上的双进人裁清单（`nb:<票>:<场>`，`source`「排面无据」，写 `reason`、`hole`）。
- `adversary` 写 {{`by`, `at`, `items`}}，items＝反方条数。

这一轮没有 Jun 裁决，也不代裁：`rulings` 写 `{{}}`，全部按 `lean` 出票。进球彩不做：`jqc` 写 `{{"missing": "回放不做进球彩"}}`。`gates`、`pending` 不写。

把完整的 `final` 对象（含第一步各块；T1–T4 有改动的在留痕里写明改了哪一格、为什么）写进 `输出/final.json`，留痕接着写 `输出/final-review.md`。
