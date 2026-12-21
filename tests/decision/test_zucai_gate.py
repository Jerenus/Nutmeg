# tests/decision/test_zucai_gate.py
from datetime import date, datetime
from pathlib import Path

import pytest

from nutmeg.decision.zucai_gate import InsaleIssue, gate, parse_insale

# 500.com 在售页把当前期号与官方截止时间都渲染在服务端(2026-08-10 实抓形状)。
_PAGE = (
    '<div class="zcfilter-qih"><ul class="qih-list qih-list2">'
    '<li class="chked" data-expect="26103" ><i class="ico-chk"></i>当前第26103期</li>'
    '</ul></div><span class="zcfilter-endtime">官方售彩截止时间：08-11 22:00</span>'
)


def test_parse_extracts_issue_and_deadline():
    got = parse_insale(_PAGE, today=date(2026, 8, 10))
    assert got == InsaleIssue(issue="26103", deadline=datetime(2026, 8, 11, 22, 0),
                              source_url=got.source_url)


def test_parse_returns_none_when_page_shape_changes():
    """页面改版必须是"探测失败",不能悄悄变成"今日无期"——后者会让备料静默停摆。"""
    assert parse_insale("<html>维护中</html>", today=date(2026, 8, 10)) is None
    assert parse_insale('当前第26103期', today=date(2026, 8, 10)) is None   # 缺截止时间


def test_deadline_year_inferred_across_new_year():
    """MM-DD 补年份:12-31 与 01-02 在跨年那几天都要落对,不能一律用 today.year。"""
    page = _PAGE.replace("08-11 22:00", "01-02 20:00")
    assert parse_insale(page, today=date(2026, 12, 31)).deadline.year == 2027
    page = _PAGE.replace("08-11 22:00", "12-31 20:00")
    assert parse_insale(page, today=date(2027, 1, 1)).deadline.year == 2026


def test_is_sale_day_is_deadline_day_not_draw_day():
    """备料的触发日是**销售截止日**,不是开奖日(26102 截止 8/09、开奖 8/10)。"""
    insale = InsaleIssue("26102", datetime(2026, 8, 9, 20, 0))
    assert insale.is_sale_day(date(2026, 8, 9))
    assert not insale.is_sale_day(date(2026, 8, 10))


def test_gate_speaks_in_all_three_states():
    """三种状态都必须有文案。不说话的任务和死掉的任务从外面看完全一样(7/21 教训)。"""
    sale_day, msg = gate(today=date(2026, 8, 11), fetcher=lambda _u: _PAGE)
    assert sale_day.issue == "26103" and "今日有期" in msg

    _, msg = gate(today=date(2026, 8, 10), fetcher=lambda _u: _PAGE)
    assert "今日无期" in msg and "26103" in msg

    def boom(_url):
        raise RuntimeError("网络挂了")

    insale, msg = gate(today=date(2026, 8, 10), fetcher=boom)
    assert insale is None
    assert "探测失败" in msg and "不可当作" in msg   # 失败 ≠ 无期


def test_selected_issue_takes_priority_over_current_issue_label():
    page = ('<li data-expect="26123">当前第26123期</li>'
            '<li class="chked" data-expect="26124">官方在售第26124期</li>'
            '<span>官方售彩截止时间：09-13 20:30</span>')
    got = parse_insale(page, today=date(2026, 9, 12))
    assert got.issue == "26124"
    assert got.deadline == datetime(2026, 9, 13, 20, 30)


# 上一期已截止、下一期未开售时的在售页(2026-10-06 实抓形状):选中的仍是已截止的当前期,
# 截止时间旁边写「官方售彩已截止」,没有「售彩截止时间：」。
_CLOSED_PAGE = (
    '<div class="zcfilter-qih"><ul class="qih-list qih-list2">'
    '<li class="chked" data-expect="26135" ><i class="ico-chk"></i>当前第26135期</li>'
    '</ul></div><span class="m-r20 red f-14 b m-l">&nbsp;&nbsp;&nbsp;&nbsp;10-05 22:00'
    '&nbsp;&nbsp;&nbsp;&nbsp;官方售彩已截止</span>'
)


def test_closed_page_parses_as_the_closed_issue():
    got = parse_insale(_CLOSED_PAGE, today=date(2026, 10, 6))
    assert got.issue == "26135"
    assert got.deadline == datetime(2026, 10, 5, 22, 0)
    assert got.closed


def test_closed_issue_is_never_a_sale_day():
    """已截止的期没有可备料的销售,截止当天也不是。"""
    got = parse_insale(_CLOSED_PAGE, today=date(2026, 10, 5))
    assert not got.is_sale_day(date(2026, 10, 5))


def test_gate_reads_a_closed_page_as_no_issue_not_probe_failure():
    """10-06 误报:26135 已截止、26136 未开售是合法的「今日无期」,不是探测失败。"""
    insale, msg = gate(today=date(2026, 10, 6), fetcher=lambda _u: _CLOSED_PAGE)
    assert insale is not None and insale.closed
    assert "今日无期" in msg and "26135" in msg and "已截止" in msg
    assert "探测失败" not in msg


# 两期空档页(2026-12-21 实抓片段):26188 已截止开奖、26189 未公布。期号栏空、curexp 空、
# 对阵表 nodata、赛果回查最新一项是 26188;既没有「售彩截止时间」也没有「官方售彩已截止」。
_GAP_PAGE = (Path(__file__).parents[1] / "fixtures/zucai/sfc-gap-26188.html").read_text()


def test_gap_page_parses_as_the_last_closed_issue():
    got = parse_insale(_GAP_PAGE, today=date(2026, 12, 21))
    assert got == InsaleIssue(issue="26188", deadline=None, source_url=got.source_url,
                              closed=True)
    assert not got.is_sale_day(date(2026, 12, 21))


def test_gate_reads_a_gap_page_as_no_issue_not_probe_failure():
    """12-21 误报:两次备料都 exit 1 报「探测失败」,其实只是下一期还没公布。"""
    insale, msg = gate(today=date(2026, 12, 21), fetcher=lambda _u: _GAP_PAGE)
    assert insale is not None and insale.closed
    assert msg == "今日无期。26188 已截止,下一期未公布"


@pytest.mark.parametrize("broken", [
    _GAP_PAGE.replace('<ul class="qih-list qih-list2"></ul>', ""),        # 期号栏不见了
    _GAP_PAGE.replace('name="curexp" id="curexp" type="hidden" value=""',
                      'name="curexp" id="curexp" type="hidden" value="26189"'),  # 有当前期
    _GAP_PAGE.replace('name="curexp"', 'name="cur"'),                        # curexp 不见了
    _GAP_PAGE.replace("暂无赛事信息", ""),                                    # 对阵表不是 nodata
    _GAP_PAGE.replace("赛果回查", "往期"),                                    # 回查列表认不出
    _GAP_PAGE.replace('data-expect="', 'data-x="'),                          # 回查列表没期号
])
def test_gap_needs_every_piece_of_evidence(broken):
    """空档要有正面证据:四条缺一条就仍是探测失败,不能「什么都没找到就当无期」。"""
    assert parse_insale(broken, today=date(2026, 12, 21)) is None
    insale, msg = gate(today=date(2026, 12, 21), fetcher=lambda _u: broken)
    assert insale is None and "探测失败" in msg


@pytest.mark.parametrize(("today", "fetcher", "expect"), [
    (date(2026, 8, 11), lambda _u: _PAGE, "今日有期 26103"),                       # 在售
    (date(2026, 10, 6), lambda _u: _CLOSED_PAGE, "今日无期。26135 已截止("),      # 已截止
    (date(2026, 12, 21), lambda _u: _GAP_PAGE, "今日无期。26188 已截止,下一期未公布"),  # 空档
    (date(2026, 12, 21), lambda _u: "<html>维护中</html>", "探测失败"),            # 结构不认识
    (date(2026, 12, 21), lambda _u: (_ for _ in ()).throw(OSError("timeout")), "探测失败"),  # 网络
])
def test_gate_four_page_states(today, fetcher, expect):
    insale, msg = gate(today=today, fetcher=fetcher)
    assert expect in msg
    assert (insale is None) == ("探测失败" in msg)
