#!/usr/bin/env python3
"""Exercise a logged-in Hyprland VM while it performs a normal reboot."""

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

STOP = False
PROC_FIELDS = ("status", "stat", "cmdline", "sched")
INTERVAL = 4


def stop(_signum, _frame):
    global STOP
    STOP = True


def repaint(seconds, phase):
    end = time.monotonic() + seconds
    index = 0
    while time.monotonic() < end:
        size = os.get_terminal_size()
        width = max(1, min(size.columns - 1, 120))
        height = max(1, min(size.lines - 1, 45))
        rows = [f"\x1b[48;5;{16 + (row * 5 + index + phase) % 216}m" + " " * width for row in range(height)]
        sys.stdout.write("\x1b[H" + "\x1b[0m\n".join(rows) + "\x1b[0m")
        sys.stdout.flush()
        index += 2
        time.sleep(0.055)


def churn(seconds, counter):
    end = time.monotonic() + seconds
    count = 0
    while time.monotonic() < end:
        child = os.fork()
        if child == 0:
            time.sleep(0.022)
            os._exit(0)
        try:
            path = Path("/proc") / str(child)
            for name in PROC_FIELDS:
                (path / name).read_bytes()
        except FileNotFoundError:
            pass
        finally:
            os.waitpid(child, 0)
        count += 1
        if count % 25 == 0:
            counter.write_text(str(count), encoding="ascii")


def cpu_sample():
    fields = Path("/proc/stat").read_text(encoding="ascii").splitlines()[0].split()[1:9]
    values = list(map(int, fields))
    return sum(values), values[3] + values[4]


def emit(**values):
    print(json.dumps(values, sort_keys=True), flush=True)


def run(seconds, directory):
    if not os.environ.get("WAYLAND_DISPLAY") or not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        raise RuntimeError("The workload needs the active Hyprland Wayland environment.")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    python = sys.executable
    script = str(Path(__file__).resolve())
    children = []
    counters = [directory / f"proc-{index}.count" for index in range(2)]
    try:
        for index, counter in enumerate(counters):
            counter.write_text("0", encoding="ascii")
            children.append(subprocess.Popen([python, script, "churn", str(seconds), str(counter)]))
            children.append(subprocess.Popen(
                ["/usr/bin/foot", f"--app-id=gentoo-reboot-load-{index}", python, script,
                 "repaint", str(seconds), str(index * 19)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            ))
        count = failures = 0
        start = time.monotonic()
        report_at = start + INTERVAL
        cpu = cpu_sample()
        emit(event="start", boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
             vcpus=os.cpu_count(), duration=seconds, graphical_workers=2, proc_workers=2)
        while not STOP and time.monotonic() - start < seconds:
            if any(child.poll() not in (None, 0) for child in children):
                raise RuntimeError("A workload worker exited with an error.")
            try:
                capture = subprocess.run(
                    ["/usr/bin/grim", "-l", "0", "-"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3,
                )
                count += capture.returncode == 0
                failures += capture.returncode != 0
            except subprocess.TimeoutExpired:
                failures += 1
            now = time.monotonic()
            if now >= report_at:
                newer = cpu_sample()
                total, idle = (right - left for left, right in zip(cpu, newer))
                proc_cycles = []
                for counter in counters:
                    try:
                        proc_cycles.append(int(counter.read_text(encoding="ascii")))
                    except ValueError:
                        proc_cycles.append(0)
                emit(event="sample", elapsed=round(now - start, 1),
                     cpu_pct=round(100 * (total - idle) / max(total, 1), 1),
                     captures=count, capture_errors=failures, proc_cycles=sum(proc_cycles),
                     workers_alive=sum(child.poll() is None for child in children))
                cpu = newer
                report_at = now + INTERVAL
            time.sleep(0.08)
        emit(event="stop", interrupted=STOP, captures=count, capture_errors=failures)
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("run", "churn", "repaint"))
    parser.add_argument("seconds", type=int, choices=range(5, 241), metavar="5..240")
    parser.add_argument("argument")
    args = parser.parse_args()
    if args.role == "run":
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        run(args.seconds, Path(args.argument))
    elif args.role == "churn":
        churn(args.seconds, Path(args.argument))
    else:
        repaint(args.seconds, int(args.argument))


if __name__ == "__main__":
    main()
