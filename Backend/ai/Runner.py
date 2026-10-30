# -*- coding: utf-8 -*-
"""Helper-program runner: starts a program Jarvis downloaded (the local AI engine, the Whisper engine) as a hidden background process that
listens on 127.0.0.1 only, waits until it answers, stops it when it is idle, and makes sure it can never outlive Jarvis.

  * private: the port is chosen at random and bound to localhost; nothing is reachable from the network;
  * light: lower CPU priority than the interface, stopped after `idle_s` seconds without a request (the memory is returned to Windows);
  * safe: on Windows the process is put in a job object that kills it when Jarvis exits - even after a crash; on Linux a parent-death signal.
"""
import atexit
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

from Backend.core.Config import LOG_DIR, log

IS_WIN = sys.platform == "win32"
CREATE_NO_WINDOW, BELOW_NORMAL = 0x08000000, 0x00004000


class ServerError(Exception):
    pass


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


_job = None


def _kill_with_us(proc) -> None:
    """Windows: put the process in a job object that is killed when our handle closes (= when Jarvis ends, however it ends)."""
    global _job
    if not IS_WIN:
        return
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        if _job is None:
            class IO(ctypes.Structure):
                _fields_ = [(n, ctypes.c_ulonglong) for n in ("a", "b", "c", "d", "e", "f")]

            class BASIC(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong), ("LimitFlags", wintypes.DWORD),
                            ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

            class EXT(ctypes.Structure):
                _fields_ = [("Basic", BASIC), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                            ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
            k.CreateJobObjectW.restype = wintypes.HANDLE
            h = k.CreateJobObjectW(None, None)
            info = EXT()
            info.Basic.LimitFlags = 0x2000                          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            k.SetInformationJobObject(h, 9, ctypes.byref(info), ctypes.sizeof(info))
            _job = h
        k.AssignProcessToJobObject(_job, wintypes.HANDLE(int(proc._handle)))
    except Exception:
        log.debug("could not attach the helper process to a job object", exc_info=True)


def _linux_preexec():
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").prctl(1, 9)                       # PR_SET_PDEATHSIG, SIGKILL
    except Exception:
        pass


_all = []
_all_lock = threading.Lock()


class ManagedServer:
    """One helper process. `cmd_fn(port)` builds the command line; `ready_path` is polled until it answers 200."""

    def __init__(self, name, exe, cmd_fn, ready_path="/health", idle_s=0, env=None, ready_timeout=120.0):
        self.name, self.exe, self.cmd_fn, self.ready_path = name, Path(exe), cmd_fn, ready_path
        self.idle_s, self.env, self.ready_timeout = idle_s, env or {}, ready_timeout
        self.proc = None
        self.port = 0
        self.last_used = time.time()
        self.started = 0.0
        self.busy = 0
        self.lock = threading.RLock()
        with _all_lock:
            _all.append(self)

    # --- state
    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def touch(self):
        self.last_used = time.time()

    def pid(self) -> int:
        return self.proc.pid if self.alive() else 0

    def memory(self) -> int:
        try:
            import psutil
            return psutil.Process(self.proc.pid).memory_info().rss if self.alive() else 0
        except Exception:
            return 0

    def log_path(self) -> Path:
        return LOG_DIR / f"{self.name}.log"

    def log_tail(self, n=1200) -> str:
        try:
            return self.log_path().read_text(encoding="utf-8", errors="replace")[-n:].strip()
        except OSError:
            return ""

    # --- lifecycle
    def start(self) -> None:
        """Start (or reuse) the process and wait until it answers. Raises ServerError with the program's own last words if it dies."""
        with self.lock:
            if self.alive():
                self.touch()
                return
            self.port = free_port()
            cmd = [str(self.exe)] + [str(a) for a in self.cmd_fn(self.port)]
            flags = (CREATE_NO_WINDOW | BELOW_NORMAL) if IS_WIN else 0
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            logf = open(self.log_path(), "wb")
            log.info("starting %s: %s", self.name, " ".join(cmd[:1] + cmd[1:6]) + " ...")
            try:
                self.proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=str(self.exe.parent),
                                             env={**os.environ, **self.env}, creationflags=flags,
                                             preexec_fn=None if IS_WIN else _linux_preexec)
            except OSError as e:
                logf.close()
                raise ServerError(f"{self.name} could not be started ({e}).")
            finally:
                try:
                    logf.close()
                except Exception:
                    pass
            _kill_with_us(self.proc)
            self.started = time.time()
            deadline = time.time() + self.ready_timeout
            while time.time() < deadline:
                if self.proc.poll() is not None:
                    tail = self.log_tail()
                    self.proc = None
                    raise ServerError(f"{self.name} stopped while starting: {tail.splitlines()[-1][:160] if tail else 'no message'}")
                try:
                    r = requests.get(self.base + self.ready_path, timeout=1.5)
                    if r.status_code == 200:
                        self.touch()
                        return
                except requests.RequestException:
                    pass
                time.sleep(0.25)
            self.stop()
            raise ServerError(f"{self.name} did not become ready in {int(self.ready_timeout)} s.")

    def stop(self) -> None:
        with self.lock:
            p, self.proc = self.proc, None
        if p is None:
            return
        try:
            p.terminate()
            try:
                p.wait(timeout=4)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=4)
        except Exception:
            pass
        log.info("stopped %s", self.name)

    def idle_for(self) -> float:
        return time.time() - self.last_used


def stop_all() -> None:
    with _all_lock:
        servers = list(_all)
    for s in servers:
        try:
            s.stop()
        except Exception:
            pass


atexit.register(stop_all)

_reaper = None


def reap_once() -> int:
    """Stop every helper that has been idle for longer than its own `idle_s` and is not answering a request. Returns how many were stopped."""
    with _all_lock:
        servers = list(_all)
    n = 0
    for s in servers:
        try:
            if s.alive() and s.idle_s and not s.busy and s.idle_for() > s.idle_s:
                log.info("%s was idle for %d s - unloading it to free memory", s.name, int(s.idle_for()))
                s.stop()
                n += 1
        except Exception:
            pass
    return n


def start_reaper(interval=20.0) -> None:
    """One background thread that calls reap_once() regularly."""
    global _reaper
    if _reaper is not None and _reaper.is_alive():
        return

    def loop():
        while True:
            time.sleep(interval)
            reap_once()
    _reaper = threading.Thread(target=loop, daemon=True, name="helper-reaper")
    _reaper.start()
