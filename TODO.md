# What remains

- Two things that existed before 1.0.0 and are not in it:
  - The module that starts one program for one job (`Start`, `Poll`, `Cancel`, `Result`). Before it returns it needs `BYTES` for input and
    output instead of arrays of 16 KiB, the options `jobBytes`, `answerBytes` and `timeLimit` of the pool, the same names for the same
    statuses, and a module name of its own.
  - `ListenShared` and `ListenerPort`. `Net.TCP.ListenShared` of the standard library does that work; `examples/server` shows it. They need not
    return, unless a worker must tell its port before its job is done.
- Windows. Nothing was tried there; this is from reading:
  - A write to a full pipe waits until the worker reads. The pool writes a whole block at a time, so a worker that stops reading would hold up the
    program for ever, and no time limit would be looked at. A job and its answer cannot block each other, because a worker answers only
    after it has read the whole job.
  - The pool cannot be woken when a pipe has room again: Host.Events refuses that for pipes there. `Send` would then end the pool with
    HostFailed for a job over 4 KiB.
  - So the parent may send only as much as the worker has asked for. That needs a new kind of message in Workers.Frames, and with it
    a new version of the format.
- STOPGAP: a job or answer over 64 KiB is copied into one of six arrays while it is sent (`Store` in `src/Workers.ob`), and a part of a
  block that arrives becomes `BYTES` in slices (`Gather`). Oberon cannot write `BYTES` to a pipe from an offset, cut a piece out of `BYTES`, or make
  `BYTES` from a part of an array quickly. The first or second would replace `Store`, `Stored` and `WriteStored`, the third `Gather`.
  Tried on Linux x86-64, 27 December 2026:
  - Only blocks of 64 KiB, filled from the `BYTES` by index: least memory, but five times slower with Oberon 1.2.0 at 1 MiB.
  - One copy in a record as long as the largest job (1 GiB) took 12 GB of memory with 8 workers: the arena heap fills a record with zeros
    when it uses freed memory again. Hence the steps.
  - An array as long as the job needs `Storage.NewBytes`, and a program with `Storage` cannot use `Host`, of which the pool is made.
  - A job given in pieces from an array is slower than one copy, because `Bytes.Copy` needs 8 ns for each byte, and needs a second set of calls.
- On a Mac the runtime writes at most 512 bytes to a pipe in one call. That is where most of the time of a large job goes there.

## 1.1: wait for jobs and sockets together

Additions only. `OpenIn(pool, workers, options, events, cookie)` puts the workers into a set of Host.Events that the program owns, for authors of
libraries; `Handle`, `Due` and `Finished` go with it. A program on Linux held a listener, a connection and the three handles of a worker in
one set, and each woke it with its own cookie (Oberon 1.2.0 and 1.3.0). Three promises keep the way open. Do not break them:

- The number of a job is never used again in the same pool.
- A `Pool` is a name that may be copied. It holds nothing else.
- Nothing says that a pool has a set of events of its own.

## Calls that Host would need

Nothing here is built around with foreign calls.

1. **`Host.Process.EndAfter(millis: INTEGER): INTEGER`** ends this process when so much time has passed; 0 takes it back, a new call
   replaces the last. On both systems: `setitimer(ITIMER_REAL)` and no handler, as `SIGALRM` ends a process by default. A worker sets it
   when a job begins and takes it back at the end. A job with a `timeLimit` then cannot outlive its parent by more than that.
2. **`Host.Process.EndWithParent(): INTEGER`** ends this process when its parent ends, whatever it is doing. On Linux:
   `prctl(PR_SET_PDEATHSIG, SIGKILL)`, then compare `getppid()` with the parent's number from before, as the parent can be gone
   already. The signal comes when the *thread* that started the child ends. I know of no such call on a Mac: there it could return
   "unsupported", or the runtime could watch the parent from a thread of its own. This one also covers jobs without a `timeLimit`.
3. **`Host.Process.Executable(VAR path: STRING): INTEGER`**, the file that this program came from, whatever name it was started under.
   Linux: `readlink("/proc/self/exe")`. Mac: `_NSGetExecutablePath`. It replaces the search through `PATH` and closes the last gap: a
   false name that leads to another program with a pool.
4. **`Host.Process.Processors(): INTEGER`**, how many processors this process may use. Linux: `sched_getaffinity`. Mac:
   `sysctlbyname("hw.logicalcpu")`.

- On a Mac `EndAfter` is enough for the pool. `EndWithParent` may return "unsupported" there: only a job without a time limit
  can then outlive its parent.
- On Windows, not tried: a job object that the parent holds with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` for `EndWithParent`, a timer
  that ends the process for `EndAfter`, `GetModuleFileNameW` for `Executable`, `GetActiveProcessorCount` for `Processors`.
