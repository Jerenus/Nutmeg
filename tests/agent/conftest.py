import pytest


@pytest.fixture(autouse=True)
def _forget_job_processes():
    """`jobs._PROCS` 按作业号记本进程起的进程；每个测试一个新库、作业号都从 1 起，测试之间清掉。"""
    from nutmeg.agent import jobs

    jobs._PROCS.clear()
    yield
    jobs._PROCS.clear()
