# 2026-11-17 S5 起草员 §0/§1c-e 各命令沙盒只读核实（Task 8）

零模型调用。沙盒＝生产数据的沙盒副本再 rsync 一份（`--exclude archive --exclude analytics.duckdb*`），
`NUTMEG_DATA_DIR` 与 `NUTMEG_PRODUCTION_DATA_DIR` 都指向这份副本；在 S5 工作树里跑（不碰主工作区）。
期号 I=26165。每条命令前后对沙盒全部文件（logs 除外）各拍一次 shasum 快照。

| 命令 | 退出码 | 沙盒变化 | 结论 |
|---|---|---|---|
| `rsi columns` | 0 | `ontology/ontology.db-shm`、`ontology.db-wal`（0 字节）被 SQLite 关连接时清掉；`ontology.db` 本体 sha 与 mtime 都不变，无初始化、无迁移 | 进 READONLY_VERIFIED（内容零变化；清空壳 WAL 是 SQLite 读连接的正常行为） |
| `crowd pool --issue 26165` | 0 | 零变化 | 进 |
| `research fact-flags --issue 26165` | 0 | 零变化 | 进 |
| `judgment tier-edges --issue 26165` | 0 | 零变化 | 进 |
| `account month` | 0 | 零变化 | 进 |
| `judgment counter-matrix --issue 26165 --no-write` | 0 | 零变化 | 进（必须带 `--no-write`） |
| `experiments/structure_align.py --issue 26165 --data-dir <沙盒> --out <临时>` | 0 | 零变化（只写 `--out`） | 进 |
| `experiments/dead_match_align.py --issue 26165 --out <临时>` | 1（工作树里已提交的样本表没有 26165 前瞻行：「先 decision_samples_build.py --to <今日>」） | 零变化 | 进（只读；退出 1 时起草员照实写「未采」） |

另记：

- **structure_align 表格行格式**：`| 1 中国-巴林·30 | C45–56·… |`——以 `| <场号> <对阵>·<默认码> |` 开头，
  不是 `| <场号> |`。假设 4 的正则要改成 `^\|\s*(?:场\s*)?<no>(?:\s|\|)`（场号后跟空白或竖线），
  Task 15 的 `d1_line` 按此实现。
- **dead_match_align 实际读的文件**：只有 `--samples`（默认 `experiments/decision-samples-v1.jsonl`，
  相对脚本目录），不读 `.nutmeg-data`、没有 `--data-dir`。**structure_align 也读同一个样本表**
  （`--samples` 默认值相同），另读 `--data-dir`。两者输出都取决于仓库工作区里这份样本表的状态；
  主工作区该文件当前有未提交改动，本次核实只在工作树里跑、未读主工作区那份。
- **内核库 mtime**：不变。
- **共享沙盒**（工作树 `.nutmeg-data` 软链指向）`find -newer` 标记之后：零变化。
- **仓库** `git status --porcelain` 开跑前后：逐字相同。
