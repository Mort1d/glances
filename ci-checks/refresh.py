"""CPU time of the refresh of the process list. The tree is the first one of PYTHONPATH."""

import time

from glances.processes import GlancesProcesses
from glances.timer import Timer

engine = GlancesProcesses()
engine.set_sort_key('cpu_percent', auto=False)


def refresh(name, count=1):
    cpu, wall = time.process_time(), time.perf_counter()
    for _ in range(count):
        engine.update()
    cpu, wall = time.process_time() - cpu, time.perf_counter() - wall
    threads = sum(p['num_threads'] for p in engine.processlist)
    print(f'{name:26s} {len(engine.processlist)} processes, {threads} threads: {cpu / count * 1000:7.1f} ms of CPU, {wall / count * 1000:7.1f} ms', flush=True)


refresh('first')
refresh('normal (mean of 10)', 10)
engine.cache_timer = Timer(0)
refresh('command lines read again')
