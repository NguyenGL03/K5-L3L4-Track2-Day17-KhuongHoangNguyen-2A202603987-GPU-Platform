"""Section 2 · ways to run N tasks.  YOU EDIT THIS FILE.

Every runner takes the same arguments and returns the list of results in task order:
    run_xxx(fn, tasks, n) -> list
where `tasks` is a list of tuples of ints and `fn(*task)` does one unit of work.

Status:
    run_sequential   given
    run_threads      given
    run_processes    uses spawn and requires a picklable function
    run_async        limits concurrent IO (use the async variant of W3)
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from multiprocessing import get_context


def run_sequential(fn, tasks, n=1):
    return [fn(*t) for t in tasks]


def run_threads(fn, tasks, n):
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(lambda t: fn(*t), tasks))


def run_processes(fn, tasks, n):
    with ProcessPoolExecutor(max_workers=n, mp_context=get_context("spawn")) as ex:
        futures = [ex.submit(fn, *task) for task in tasks]
        return [future.result() for future in futures]


async def run_async(afn, tasks, n):
    """Run `afn(*task)` coroutines with at most n in flight. Return results in task order."""
    if n < 1:
        raise ValueError("n must be positive")
    semaphore = asyncio.Semaphore(n)

    async def run_task(task):
        async with semaphore:
            return await afn(*task)

    async with asyncio.TaskGroup() as group:
        scheduled = [group.create_task(run_task(task)) for task in tasks]
    return [task.result() for task in scheduled]


RUNNERS = {"sequential": run_sequential, "threads": run_threads, "processes": run_processes}
