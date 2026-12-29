"""Compare every stat of glances.processes_windows with psutil, for all the processes of this machine."""

import os
import platform
import subprocess
import sys
import time

import psutil

from glances.processes_windows import FIELDS, ProcessTable

ATTRS = ['status', 'num_threads', 'cpu_percent', 'memory_percent', 'cpu_times', 'io_counters', 'memory_info']
print(platform.platform(), platform.machine(), '| Python', sys.version.split()[0], platform.architecture()[0], '| psutil', psutil.__version__)

quiet = {'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(100)'], **quiet)
time.sleep(1)
stopped = psutil.Process(child.pid)
stopped.suspend()
time.sleep(0.5)

table = ProcessTable()
processes = {p.pid: p for p in psutil.process_iter()}


def grab():
    stats = {}
    for pid, p in processes.items():
        try:
            stats[pid] = dict(p.as_dict(ATTRS, ad_value='DENIED'), born=psutil.Process(pid).create_time())
        except psutil.NoSuchProcess:
            pass
    return stats


def inside(before, value, after, error=1e-6):
    return min(before, after) - error <= value <= max(before, after) + error


# psutil 8 rounds memory_percent to 2 decimals
ERROR = {'memory_percent': 0.0051 if int(psutil.__version__.split('.')[0]) >= 8 else 1e-6}


def again(pid, attr, field):
    """Read a value which moved again, for this process alone."""

    def get(stat):
        return getattr(stat, field) if field else stat

    for _ in range(30):
        try:
            before = get(getattr(processes[pid], attr)())
            value = get(table.read([attr])[pid][attr])
            if inside(before, value, get(getattr(processes[pid], attr)()), ERROR.get(attr, 1e-6)):
                return True
        except (psutil.NoSuchProcess, KeyError):
            return True
    return False


grab(), table.read(ATTRS), time.sleep(2)
before = grab()
start = time.perf_counter()
stats = table.read(ATTRS)
elapsed = time.perf_counter() - start
after = grab()
common = [pid for pid in stats if pid in before and pid in after and before[pid]['born'] == after[pid]['born']]
print(f'{len(stats)} processes in the table, {len(common)} compared, table read in {elapsed * 1000:.1f} ms')
print('suspended child:', stats[child.pid]['status'], '| psutil:', stopped.status())
print('stopped:', sum(stats[pid]['status'] == 'stopped' for pid in common), '| no thread:', [pid for pid in common if not stats[pid]['num_threads']])
wrong = [pid for pid in common if stats[pid]['status'] not in (before[pid]['status'], after[pid]['status'])]
wrong += [(pid, attr) for pid in common for attr in FIELDS if stats[pid][attr]._fields != before[pid][attr]._fields]
print('wrong status or fields:', wrong)
never = []
for attr, field in [('num_threads', None), ('memory_percent', None)] + [
    (attr, field) for attr in FIELDS for field in stats[os.getpid()][attr]._fields
]:
    moved = []
    for pid in common:
        x, y, z = (getattr(s[pid][attr], field) if field else s[pid][attr] for s in (before, stats, after))
        if not inside(x, y, z, ERROR.get(attr, 1e-6)):
            moved.append(pid)
    # The memory of this process holds the buffer of the table while it is read
    bad = [pid for pid in moved if not again(pid, attr, field) and not (pid == os.getpid() and attr.startswith('memory'))]
    # Without threads: the Secure System. Its memory is not the same for an administrator (GetProcessMemoryInfo)
    never += [(pid, attr, field) for pid in bad if stats[pid]['num_threads'] or not attr.startswith('memory')]
    print(f'{attr + ("." + field if field else ""):34s} compared {len(common)}, moved during the test {len(moved)}, still different when read again {len(bad)}')
    for pid in bad[:3]:
        get = (lambda stat: getattr(stat, field)) if field else (lambda stat: stat)
        name = processes[pid].name() or 'no name'
        for _ in range(2):
            x, y, z = get(getattr(processes[pid], attr)()), get(table.read([attr])[pid][attr]), get(getattr(processes[pid], attr)())
            print(f'    {name} ({pid}): psutil {x}, table {y}, psutil {z}, table - psutil {y - z}')
            time.sleep(0.2)
close = sum(abs(stats[pid]['cpu_percent'] - before[pid]['cpu_percent']) <= 5 for pid in common if pid)
print(f'cpu_percent: within 5 points of psutil for {close} of {len(common) - (0 in common)} (not measured over the same interval)')
stopped.resume()
child.kill()
sys.exit(1 if wrong or never else 0)
