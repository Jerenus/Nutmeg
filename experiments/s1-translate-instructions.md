# Translation task: Chinese football pre-match research → English

You are translating pre-match football research notes from Chinese into English. The English text will be used to train a small text model, so **faithfulness and consistency matter more than style**.

## Input

A JSON file `zh-NNN.json` in this directory (the caller tells you which NNN). It is a list of matches:

```json
[{"id": "...", "fields": [{"k": "0", "where": "@home", "zh": "..."}, {"k": "1", "where": "@away", "zh": "..."}, ...]}]
```

`where` only tells you what the string is (`@home` / `@away` / `@league` are the names of the two teams and the competition; `summary`, `style_matchup`, `tactical_scenarios[0]`, `home_state`, `hole_location.detail`, `underdog_path.routes[1]`, `crash_markers[0]` … are sections of the research). Use it as context; do not translate it.

## How to translate each `zh`

- Translate the **whole** string, completely. Do not summarise, shorten, explain, reorder, or add anything. Keep every fact, number, score, date, name, hedge and source mention (URLs and text already in Latin script stay exactly as they are). Keep symbols such as ⚠️ and markers such as 1) 2) ①.
- Use only what is in the text. Do not use any knowledge of how these matches turned out, do not look anything up, no web access.
- An empty `zh` gets an empty string.
- Names: `@home`, `@away`, `@league` → the usual English name of the club / national team / competition if you know it, otherwise transliterate. Use the same English name for that team everywhere in that match's fields. Players and coaches: usual English spelling, otherwise transliterate.
- Keep code-like tokens unchanged: `q2`, `had`, `hhad`, `F14`, `r3`, `-0.25`, `3/1/0`, `pp`.
- Fixed vocabulary (always use these):
  - 主队 / 客队 → the home side / the away side
  - 热门 → favourite；弱方 / 冷门方 → underdog；翻车 → upset (the favourite fails to win)
  - 锚方 → anchor side；中轴 → spine；洞 / 洞位 → hole (a weakness in a unit)；价内 / 未价 → priced in / not priced in
  - 强弱天平 → strength balance；表态 → stance；崩塌故事 → collapse story
  - 胜平负 → 1X2；让球 → handicap；让胜 / 让平 / 让负 → handicap win / handicap draw / handicap loss
  - 大球 / 小球 → over / under；零封 → clean sheet；轮换 → rotation；伤停 → injuries and suspensions
  - 体彩 → Sporttery (China Sports Lottery)；竞彩 → Jingcai；足彩 / 胜负彩 → Zucai (14-match pool)；任九 → Renjiu
  - 国际盘 / 国际欧赔 → international odds；去水 → de-vigged；隐含概率 → implied probability
  - 未证实 → unconfirmed；待确认 → to be confirmed

## Output

Write files `en-NNN-p1.json`, `en-NNN-p2.json`, … in the same directory with the Write tool: **3 matches per file**, in input order (the last file may hold fewer). Each file is a JSON list:

```json
[{"id": "<same id, unchanged>", "fields": {"0": "<English>", "1": "<English>", ...}}]
```

- Every `k` of the match must appear exactly once in `fields`, with the same key.
- Valid UTF-8 JSON: escape double quotes and newlines inside strings.
- Do not read or change any other file in this directory.

When finished, reply with one line: how many matches you wrote, into how many files, and whether you checked that the files parse and the keys match.
