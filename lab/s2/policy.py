"""Section 2 · autoscaling policies.  YOU EDIT THIS FILE (policy_queue).

A policy is called every DECIDE_EVERY seconds with an observation and a dict it may use
as memory. It returns the number of workers it wants (the controller clamps to [MIN, MAX]).

    Obs fields:
      t            seconds since start
      waiting      tasks in the queue, not started
      running      tasks being served right now
      ready        workers that finished cold start and take work
      starting     workers still in cold start (they cost money, serve nothing)
      cpu          mean CPU utilisation of ready workers, 0..1
      cold_s       cold start of one worker, seconds (from your Section 1 result)
      capacity     tasks/s one ready worker can serve
"""
from __future__ import annotations

import math
from dataclasses import dataclass

MIN_WORKERS, MAX_WORKERS = 1, 16
DECIDE_EVERY = 5


@dataclass
class Obs:
    t: float
    waiting: int
    running: int
    ready: int
    starting: int
    cpu: float
    cold_s: float
    capacity: float


def policy_cpu(obs: Obs, mem: dict) -> int:
    """Baseline, shaped like the Kubernetes HPA: desired = ceil(current * metric / target),
    tolerance 10 %, scale-down only after the recommendation has stayed lower for 30 s."""
    target, tol, window = 0.60, 0.10, 30
    current = obs.ready + obs.starting
    ratio = obs.cpu / target
    desired = current if abs(ratio - 1) <= tol else math.ceil(current * ratio)
    hist = mem.setdefault("recs", [])
    hist.append((obs.t, desired))
    mem["recs"] = hist = [(t, d) for t, d in hist if obs.t - t <= window]
    if desired < current:
        desired = max(d for _, d in hist)
    return desired


def policy_queue(obs: Obs, mem: dict) -> int:
    """Provision from the queue trend and drain workers after a sustained lull."""
    current = obs.ready + obs.starting
    previous_t, previous_waiting = mem.get("last_sample", (obs.t - DECIDE_EVERY, 0))
    mem["last_sample"] = obs.t, obs.waiting

    if obs.waiting > 0:
        mem.pop("empty_since", None)
        growth = (obs.waiting - previous_waiting) / max(1.0, obs.t - previous_t)
        # Ready workers are the capacity already draining a nonempty queue.
        arrival_rate = max(0.0, obs.ready * obs.capacity + growth)
        backlog_at_ready = max(0.0, obs.waiting + growth * obs.cold_s)
        recovery_s = max(DECIDE_EVERY, obs.cold_s)
        desired = math.ceil((arrival_rate + backlog_at_ready / recovery_s) / obs.capacity)
        return min(MAX_WORKERS, max(current, desired))

    empty_since = mem.setdefault("empty_since", obs.t)
    if obs.t - empty_since >= max(2 * DECIDE_EVERY, obs.cold_s):
        return max(MIN_WORKERS, current - 1)
    return current


POLICIES = {"cpu": policy_cpu, "queue": policy_queue}
