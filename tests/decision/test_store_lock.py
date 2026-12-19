"""画像库写锁（2026-12-19）：多个写手（研究回写、终审手工取代、批量写入、赛后画像）同时写时，
谁也不能把别人刚写的笔记冲掉，读者也不能读到写了一半的文件。"""
import multiprocessing as mp
from pathlib import Path

from nutmeg.decision.entities import add_profile_note
from nutmeg.decision.ontology import Team
from nutmeg.decision.store import DecisionStore

TEAMS = ("ger-bayer-leverkusen", "ger-eintracht-frankfurt")


def _make(base: Path) -> DecisionStore:
    store = DecisionStore(base)
    for team_id in TEAMS:
        store.upsert(Team(team_id=team_id, name_zh=team_id, profile_notes=[]))
    return store


def _writer(base: str, worker: int, rounds: int) -> None:
    store = DecisionStore(base)
    for i in range(rounds):
        for team_id in TEAMS:
            add_profile_note(store, team_id=team_id, key=f"obs_w{worker}_{i}",
                             note=f"写手 {worker} 第 {i} 条", evidence="https://x.test",
                             at="2026-12-19")


def _reader(base: str, rounds: int, out) -> None:
    store = DecisionStore(base)
    bad = 0
    for _ in range(rounds):
        if {t.id for t in store.load(Team)} != set(TEAMS):
            bad += 1
    out.put(bad)


def test_concurrent_writers_on_the_same_teams_lose_nothing_and_readers_never_see_half_a_file(
        tmp_path):
    base = tmp_path / "decision"
    _make(base)
    ctx = mp.get_context("spawn")
    workers, rounds = 6, 8
    out = ctx.Queue()
    procs = [ctx.Process(target=_writer, args=(str(base), w, rounds)) for w in range(workers)]
    procs.append(ctx.Process(target=_reader, args=(str(base), 400, out)))
    for proc in procs:
        proc.start()
    for proc in procs:
        proc.join(120)
        assert proc.exitcode == 0
    store = DecisionStore(base)
    for team_id in TEAMS:
        keys = {n["key"] for n in store.get(Team, team_id).profile_notes}
        assert keys == {f"obs_w{w}_{i}" for w in range(workers) for i in range(rounds)}
    assert out.get(timeout=10) == 0
    assert not list(base.glob(".*.tmp"))            # 原子写不留临时文件


def test_lock_is_reentrant_within_a_thread_so_wrapped_writers_can_nest(tmp_path):
    store = _make(tmp_path / "decision")
    with store.lock(), store.lock():
        add_profile_note(store, team_id=TEAMS[0], key="obs_a", note="a",
                         evidence="https://x.test", at="2026-12-19")
    assert store.get(Team, TEAMS[0]).profile_notes[0]["key"] == "obs_a"
    assert (tmp_path / "decision" / ".decision-store.lock").exists()


def test_a_writer_waits_for_a_held_lock_instead_of_overwriting(tmp_path):
    base = tmp_path / "decision"
    store = _make(base)
    ctx = mp.get_context("spawn")
    with store.lock():
        proc = ctx.Process(target=_writer, args=(str(base), 9, 1))
        proc.start()
        proc.join(2)
        assert proc.is_alive()                       # 锁在我手里，它只能等
        store.upsert(Team(team_id=TEAMS[0], name_zh="改名", profile_notes=[]))
    proc.join(60)
    assert proc.exitcode == 0
    team = store.get(Team, TEAMS[0])
    assert team.name_zh == "改名" and [n["key"] for n in team.profile_notes] == ["obs_w9_0"]
