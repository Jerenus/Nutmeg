# ruff: noqa: E501
"""分析包七步版式（Jun 2026-12-30，26191 起）：顺序、一条不丢、锚点、亲定票、换读法、回看小字、旧期不变。"""
import copy
import json
import re
from html.parser import HTMLParser

import pytest
from typer.testing import CliRunner

from nutmeg.decision import double_basis, jun_intent, packet_final, upset_tier
from nutmeg.decision import packet_page as pp
from nutmeg.decision import packet_steps as ps
from nutmeg.interfaces.cli import app
from tests.decision.test_packet_page import ALIGN, DEAD, MATRIX, SLIM_RESEARCH
from tests.decision.test_two_paths import AT, ISSUE, _build, _doc, _packet

FACES14 = " ".join(f"{n}:{'310' if n in (4, 7) else '3'}" for n in range(1, 15))
JUN = {"at": "2026-12-30T18:53+08:00", "by": "jun", "status": "选号截图，未登记", "price_built_at": AT,
       "note": "说明原文在此", "cap_forced_singles": {"胜负彩": ["1"]},
       "tickets": [{"label": "胜负彩 · 两包", "channel": "shengfucai", "faces": FACES14, "notes": 9, "price": 18, "p": 0.75},
                   {"label": "任九票一", "channel": "renjiu", "faces": "1:31 " + " ".join(f"{n}:3" for n in range(2, 10)),
                    "notes": 2, "price": 4, "p": 12.03}]}
MD = """# 足彩 26191 分析包 · 测试联赛

**V1**：版本状态原文。

## §0 结论屏

停售行原文。

**三句结论**

1. 第一句结论原文。

**帽与刹车**：照常原文。

## §1 决策表

一览读法原文。

| 场 | 市场 |
|---|---|
| 1 | 70/18/12 |

一览表后说明原文。

## §1d 同结构对照

| 场 | 格 |
|---|---|
| 1 甲-乙 | 正文同结构格 |

## §2 胆与票

| 场 | 胆 |
|---|---|
| 1 | 胆表格原文 |

合看表原文。

## 进球彩（只作阅读）

进球彩正文原文。

## 逐场卡（m1–m14）

卡前说明原文。

<details id="m1" open><summary><b>1 主1-客1</b>｜市场 70.2/17.6/12.2</summary>

**读法**：主1明显占优。这一句别处没有。

**1 读法与默认动作**｜主1明显占优。

**5 反证矩阵（本场的行，机器底稿）**｜矩阵原文

</details>

## §3 桥

桥原文。

## §4 审票登记

审票原文。

## §5 复盘

复盘原文。

## 页尾 · 跨场原表

页尾原文。
"""


@pytest.fixture
def root(tmp_path):
    z = tmp_path / "zucai"
    z.mkdir()
    packet = _packet()
    fair = _doc()["legs"]
    for r in packet["rows"]:
        f, no = fair[r["no"]]["fair"], int(r["no"])
        r.update(market={"3": round(f["home"] * 100, 1), "1": round(f["draw"] * 100, 1), "0": round(f["away"] * 100, 1)},
                 hole=("锚方·防线·价内（缺中卫）", "两边·锋线·未价", "弱方·中场·价内", "无洞（中轴齐）")[no % 4],
                 flip="客队·真实·价内·反击 → 1(20)", watch=f"看点{no}", read=f"读法{no}", lineup_at="21:30",
                 draw_read={"tier": ("最像平", "有明确平局理由", "不像平")[no % 3], "reason": f"平局理由{no}"},
                 card={"power": f"强弱{no}", "gaps": f"缺口{no}", "flip": f"怎么翻{no}", "later": f"等到{no}"},
                 d1={"cell": "B·fav", "layer": "档", "n": 28, "open": "23/3/2", "hot_pct": 82, "p1": 70, "diff": 12 if no == 5 else 1})
    packet |= {"issue": ISSUE, "built_at": "2026-12-30T09:00+08:00", "jun_intent": JUN, "two_paths": _build(packet),
               "default": {"action": "出票", "reason": "理由原文"},
               "main_shape": {"label": "主形", "faces": {str(n): "3" for n in range(1, 10)}, "price": 2, "p": 0.01},
               "decisions": [{"q": "要定的问题原文", "view": "我的看法原文", "matches": ["1"]}],
               "alternatives": [{"label": "初稿", "faces": {str(n): "31" if n > 2 else "3" for n in range(1, 10)}, "price": 256, "p": 0.09}]}
    issue = {"issue_id": ISSUE, "sale_deadline": "2099-12-30 22:00", "matches": [
        {"match_no": n, "competition": "英超", "home_team": f"主{n}", "away_team": f"客{n}", "kickoff_bj": "2099-12-30 23:00"}
        for n in range(1, 15)]}
    for name, doc in (("packet", packet), ("legs-base", _doc()), ("issue", issue), ("research-m1", SLIM_RESEARCH)):
        (z / f"{ISSUE}-{name}.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    for name, text in (("packet", MD), ("counter-matrix", MATRIX), ("structure-align", ALIGN), ("dead-align", DEAD)):
        (z / f"{ISSUE}-{name}.md").write_text(text, "utf-8")
    return tmp_path


@pytest.fixture
def view(root):
    return pp.load(root, ISSUE)


class _Text(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.text, self.ids, self.skip, self.depth, self.first = [], [], 0, 0, []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("style", "script")
        self.depth += tag == "details"
        self.ids += [v for k, v in attrs if k == "id"]

    def handle_endtag(self, tag):
        self.skip -= tag in ("style", "script")
        self.depth -= tag == "details"

    def handle_data(self, data):
        data = re.sub(r"\s+", "", data)
        if data and not self.skip:
            self.text.append(data)
            if not self.depth:
                self.first.append(data)


# 新版式里不再出现的只有这些：老版式的壳子（分隔条、跳转条的字、收起按钮、页脚的包装句）。
# 另外两样是「逐字重复的第二份」，文字本身都还在：卡首段落里和本卡其他格逐字相同的句子（按句核）、
# 逐场卡第 8 格（换成跳到第 4 步平局判读全表的链接，全表里是同一份字）。
GONE = {"底稿·完整分析包", "以下是原来的整页，一段不删", "全部收起"}
NAV = re.compile(r'<nav class="jump".*?</nav>', re.S)


def _lost(old: str, new: str) -> list[str]:
    have = "".join(_Text(new).text)
    out = []
    for text in _Text(NAV.sub("", old)).text:
        if text in have or text in GONE:
            continue
        out += [x for x in (s.strip("｜。；") for s in re.split(r"(?<=[。；｜])", text)) if x and x not in have]
    return out


def test_every_piece_of_text_on_the_old_page_is_still_on_the_new_one(view):
    old, new = pp.render(view, steps=False), pp.render(view, steps=True)
    assert len(_Text(old).text) > 800
    assert _lost(old, new) == []
    assert _lost(old, new.replace("桥原文。", "").replace("平局理由3", ""))        # 真丢了会报


def test_old_anchors_are_all_kept_once_and_card_eight_points_to_the_draw_table(view):
    old, new = _Text(pp.render(view, steps=False)), _Text(pp.render(view, steps=True))
    assert set(old.ids) - set(new.ids) == {"fold"}                                  # 收起按钮换成 foldall
    assert len(new.ids) == len(set(new.ids))
    page = pp.render(view, steps=True)
    assert "这一句别处没有" in page and page.count('href="#draw"') == 14


def test_the_seven_steps_come_in_order_with_everything_folded(view):
    page = pp.render(view, steps=True)
    order = [page.index(x) for x in ('<nav class="jump steps"', 'id="p0"', 'id="junintent"', *(f'id="p{n}"' for n in range(1, 8)), 'id="arc"')]
    assert order == sorted(order)
    assert "<details class=\"pf\" open" not in page and not re.search(r'<details class="card"[^>]* open', page)
    assert 'id="foldall" hidden' in page and "localStorage" in page
    first = "".join(_Text(page).first)                                              # 不点开就能看到的字
    for text in ("②初稿D0", "①14场看法稿", "③胜负彩初稿", "④字典主形", "⑤白防线形", "第一印象（盲看，未验证）", "系统一：热门不胜",
                 "热/平/冷", "23/3/2", "试行", "平局理由3", "Jun亲定票", "选号截图，未登记", "帽逼单：场1"):
        assert text in first, text
    for text in ("桥原文", "进球彩正文原文", "停售行原文", "页尾原文"):
        assert text not in first, text
    p3 = page[page.index('id="p3"'):page.index('id="p4"')]
    assert p3.count('class="st14"') == 2 and "收单顺序表（帽逼单：胜负彩 场 6）" in p3 and 'id="cutorder"' in p3
    p7 = page[page.index('id="p7"'):page.index('id="arc"')]
    assert 'id="twopaths"' in p7 and "<h3>交叉格</h3>" in p7 and "还没裁的" in p7
    assert "前瞻实验进度" in page[page.index('id="arc"'):]
    assert "空仓" not in page


def test_the_two_attributes_packet_check_reads_are_still_written(view):
    page = pp.render(view, steps=True)
    side = {"rows": view["packet"]["rows"], "final": view["packet"]["final"], upset_tier.FIELD: view["upset_tiers"]}
    assert 'data-zero-cut="' in page and page.count('data-upset-tiers="') == 1
    assert "页面标的一致" in double_basis.zero_check(view["packet"], ISSUE, page)
    assert "和页面一致" in upset_tier.check(side, ISSUE, page)[0]


def test_the_issue_number_decides_the_layout(view, monkeypatch):
    monkeypatch.setattr(ps, "FROM", 26191)
    assert [ps.shown(x) for x in ("26190", "26191", "x")] == [False, True, False]
    assert 'id="p1"' in pp.render(view) and 'id="p1"' not in pp.render(view, steps=False)
    assert 'id="p1"' not in pp.render({**view, "issue": "26190"})


def test_jun_tickets_only_show_when_the_sidecar_has_them(view):
    page = pp.render(view, steps=True)
    assert "亲定胜负彩和主形不同的格" in page and "说明原文在此" in page
    assert "按「Jun 亲定票」看" in page
    none = pp.render({**view, jun_intent.FIELD: None}, steps=True)
    assert "junintent" not in none and "Jun 亲定票" not in none and "按「分析链·主形」看" in none


def test_jun_intent_format_is_checked_but_never_blocks(root):
    assert jun_intent.check_lines({}) == [] and jun_intent.check_lines({"jun_intent": JUN}) == []

    def errors(edit):
        doc = copy.deepcopy(JUN)
        edit(doc)
        return "；".join(jun_intent.check_lines({"jun_intent": doc}))

    assert "缺 status" in errors(lambda d: d.pop("status")) and ".by 要写 jun" in errors(lambda d: d.update(by="bot"))
    assert "faces 写法不对" in errors(lambda d: d["tickets"][1].update(faces="1:13 2:3"))
    assert "场数不对" in errors(lambda d: d["tickets"][0].update(faces="1:3 2:3"))
    assert "按票面是 9 注" in errors(lambda d: d["tickets"][0].update(notes=8))
    assert "单倍是 ¥18" in errors(lambda d: d["tickets"][0].update(price=20))
    assert errors(lambda d: d["tickets"][0].update(price=36)) == ""                 # 倍投
    assert "票面上不是单" in errors(lambda d: d.update(cap_forced_singles={"胜负彩": ["4"]}))
    assert "对不上：任九票九" in errors(lambda d: d.update(cap_forced_singles={"任九票九": ["1"]}))
    assert "非空列表" in errors(lambda d: d.update(tickets=[])) and jun_intent.check_lines({"jun_intent": "x"})

    run = lambda: CliRunner().invoke(app, ["judgment", "packet-check", "--issue", ISSUE, "--data-dir", str(root)])  # noqa: E731
    good = run()
    side = root / "zucai" / f"{ISSUE}-packet.json"
    doc = json.loads(side.read_text("utf-8"))
    doc["jun_intent"].pop("status")
    side.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    bad = run()
    assert "jun_intent" not in good.output and "jun_intent 缺 status" in bad.output and "只报不拦" in bad.output
    assert bad.exit_code == good.exit_code


def _moved(quoted, now, tier=None):
    row = {"no": "1", "tier": tier, "market": dict(zip("310", quoted, strict=True))}
    return ps.moved([row], {"1": {"fair": dict(zip(("home", "draw", "away"), (x / 100 for x in now), strict=True))}})


def test_matches_that_changed_reading_are_marked_not_recomputed(view):
    got = _moved((27.6, 25.6, 46.8), (27.0, 25.8, 47.2))                            # 26190 场 4：边线内按 D，出了边线是 C
    assert (got[0]["was"], got[0]["to"]) == ("D", "C")
    assert _moved((18.8, 22.1, 59.0), (19.1, 22.4, 58.5), "b")[0]["to"] == "C"      # 场 9：59.0 恰在边线上，以旁车写的 b 为准
    assert _moved((18.8, 22.1, 59.0), (19.1, 22.4, 58.5), "C") == []
    assert _moved((60, 20, 20), (61, 20, 19)) == []
    assert _moved((47.5, 5, 47.4), (47.4, 5, 47.6))[0]["turned"] == ("3", "0")      # 档没变、热门换边
    assert 'id="moved"' not in pp.render(view, steps=True)
    rows = copy.deepcopy(view["packet"]["rows"])
    rows[0]["market"], rows[0]["tier"] = {"3": 70.0, "1": 18.0, "0": 12.0}, "B"
    page = pp.render({**view, "packet": {**view["packet"], "rows": rows}}, steps=True)
    warn = page[page.index('id="moved"'):][:400]
    assert "场 1 主1-客1：B→" in warn and "没有重算" in warn and "现读" in page


def test_each_step_names_its_price_time_and_flags_the_ones_that_differ(view):
    page = pp.render(view, steps=True)
    assert "主价刻 12-30 10:00" in page and "三面价：12-30 10:00（主价刻）" in page
    assert '<p class="ps-at off">档位按出包价，包写于：12-30 09:00（和主价刻 12-30 10:00 不同）</p>' in page


def test_the_four_references_carry_their_lookback_line_only_in_the_new_layout(view):
    page, old = pp.render(view, steps=True), pp.render(view, steps=False)
    part = lambda a, b: page[page.index(f'id="{a}"'):page.index(f'id="{b}"')]  # noqa: E731
    card = part("m1", "m2")
    for key, text in (("same", part("p3", "p4")), ("draw", part("p4", "p5")), ("banker", part("p5", "p6")),
                      ("same", card), ("shadow", card)):
        assert ps.LOOKBACK[key] in text, key
    assert "1,195 场" in ps.LOOKBACK["same"] and "390 场" in ps.LOOKBACK["draw"]
    assert "28 期" in ps.LOOKBACK["banker"] and "1,049 场" in ps.LOOKBACK["shadow"]
    assert "回看（" not in old and ps.LOOKBACK_SOURCE in page
    first = "".join(_Text(page).first)
    assert all(re.sub(r"\s", "", ps.LOOKBACK[k]) in first for k in ("same", "draw", "banker"))


def test_the_nearest_ten_line_is_off_on_the_card_face_and_masks_counted_matches(monkeypatch):
    row = {"outcome": "fav", "p_fav": 0.6, "p_draw": 0.2, "tags": [], "slips": [], "face": "3"}
    near = {"k": 2, "rows": [row, {**row, "outcome": "dog", "f27": True}], "tags": {},
            "outcomes": {"fav": 1, "draw": 0, "dog": 1}, "expected": {"fav": 1.2, "draw": 0.4, "dog": 0.4}}
    assert ps.SHOW_NEAR_LINE is False and ps.near_line({"near": near}) == ""
    monkeypatch.setattr(ps, "SHOW_NEAR_LINE", True)
    assert "最像 1 场 热/平/冷 1/0/0" in ps.near_line({"near": near}) and "另 1 场遮住" in ps.near_line({"near": near})
    assert ps.near_line(None) == ps.near_line({"near": None}) == ""


def test_card_lead_drops_only_sentences_said_word_for_word_elsewhere():
    assert ps.fresh_text("**甲**占优。乙缺人。", "<b>甲</b>占优。") == "乙缺人。"
    assert ps.fresh_text("| 甲占优 |", "甲占优") == "| 甲占优 |"                       # 表格不拆
    assert ps.fresh_text("甲占优。", "甲占优") == ""


def test_missing_parts_are_named_not_raised(root, tmp_path):
    view = pp.load(root, ISSUE)
    early = {**view, "packet": {**view["packet"], "final": None}, jun_intent.FIELD: None, "two_paths": None}
    page = pp.render(early, steps=True)
    assert packet_final.MISSING_NOTE in page and "终审定稿还没有" in page and '<details class="pf" open><summary>出包时要你定的 1 件事' in page
    assert _lost(pp.render(early, steps=False), page) == []
    (tmp_path / "x" / "zucai").mkdir(parents=True)
    empty = pp.render(pp.load(tmp_path / "x", ISSUE), steps=True)
    assert "缺 26191-packet.json" in empty and "缺正文 26191-packet.md" in empty


def test_results_and_the_review_move_to_the_front_after_the_draw(view):
    page = pp.render({**view, "results": {"label": "赛果：测试", "faces": {"1": "3"}}}, steps=True)
    assert page.index("赛果：测试") < page.index('id="s5"') < page.index('id="p0"')
    before = pp.render(view, steps=True)
    assert before.index('id="arc"') < before.index('id="s5"')
