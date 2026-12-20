# @oberon/workers

One process per job for Linux x86-64. The parent uses Host.Workers and
Host.Events. Independent jobs can run on separate cores. The caller owns
the admission limit, scheduling, timeouts and any retry policy. There is
no implicit respawn or shared memory.

## Workers API

Pass one zero-initialized `VAR job: Workers.Job` first. Keep a single owner
and never copy an active job. The record includes two fixed byte buffers
and opaque resources. Successful admission snapshots the request.
The parent writes exactly `count` bytes then closes stdin. The worker
writes a result to stdout then exits. EOF delimits both frames. Use stderr
for diagnostics. Each frame may contain zero through Limit (16,384) bytes.
Treat program paths as trusted executables. No shell, PATH search or
environment copy is involved.

| Procedure after job | Result and effect |
|---|---|
| Start(program, argument: STRING; input: ARRAY OF BYTE; count: INTEGER) | Ok on spawn, including when post-spawn setup needs cleanup. Busy for active job. Invalid, TooLarge or Failed on refusal. Only successful admission replaces prior results. |
| Active() | BOOLEAN. True until the child has been reaped and pipes closed. |
| Poll(timeoutMillis: INTEGER) | One bounded readiness wait, at most one request write, response read and reap. Use zero for nonblocking progress. Pending requires another poll. Nonnegative timeout must fit signed 32 bits. |
| Cancel() | Request hard cancellation of an active job. Continue polling until terminal. A previous failure takes precedence. |
| Status() | Invalid before admission, Pending during execution or cleanup, then Ok, Failed, TooLarge or Cancelled. Success requires all input delivered, EOF and exit code zero. |
| ExitCode() | -1 before termination, otherwise process exit code or 256 plus signal. |
| Count() | Successful response length in bytes or -1. |
| Result(VAR dst: ARRAY OF BYTE; VAR written: INTEGER) | Copy the complete successful prefix. NoSpace preserves both outputs and allows retry. Failures expose no partial data. |

Start and Cancel do not wait for process completion. Start includes the
synchronous OS operation to spawn and execute a program. Always call Poll
after admission, including during cancellation. Poll closed jobs safely.
A program hanging indefinitely requires a caller deadline. Killing a child
cannot undo effects it has already performed. Launching grandchildren
or transferring the pipes to other processes is outside this protocol.

## Shared listeners

On Linux a child can call `Workers.ListenShared(listener, local, backlog)`
with a fresh Net.TCP.Listener and a Net.IP.Endpoint. This child operation
returns **IO** statuses. On IO.Ok the child owns the listener and can use
Net.TCP.Accept and WatchListener normally. It must close the listener on
graceful exit. A failure after binding closes the new listener. On any
startup failure exit the child with a failure status.

1. Start the first child with a numeric endpoint using port zero. Give it
   an otherwise empty stdout pipe. The helper writes the assigned port
   as two big-endian bytes before the child serves. Send logs to stderr.
2. In the parent, call Poll with a bounded wait and inspect
   `Workers.ListenerPort(job, port)` while the job is Pending. This query
   returns **Workers** statuses. Pending needs more pipe input. Only Ok
   writes port. A zero port, premature EOF or completed child cannot
   establish readiness. A successful query reports startup, with no
   guarantee of continued liveness. Continue polling and enforce a deadline.
3. Launch peers with that concrete port, same address and family. Verify
   each reported port. On startup failure cancel remaining active jobs and
   poll each to completion. Keep the two-byte prefix in the final Result
   and count it against Limit. Reserve the rest for a bounded final result.
4. Stop accepting and drain existing streams in each child before normal
   exit. Cancel is a hard stop. Always poll to reap even after cancellation.

SO_REUSEPORT gives each child its own accept queue. Linux selects a listener
for each new connection without a round-robin guarantee. Other eligible
processes under the same effective user ID can join. Use Net.TCP.Listen
for exclusive binding. No socket descriptor crosses the process boundary.

The [native example](tests/src/Listeners.ob) starts two children, checks
both replies, cancels one, serves through the survivor and releases the port.
Use [the test workspace](tests/check.py) with @oberon/stdlib 1.0.0 and compiler-provided Host modules.

## Real process checks

Run `python3 tests/check.py`
with Python 3.9+ and Gritpack. The public client builds twice. Two children
must each reach a file barrier before either may process the input. This
demonstrates simultaneous live processes, without assuming CPU affinity.
The suite verifies incompatible payloads, copied inputs, 16 KiB round trips,
a 16,385-byte reply, cancellation, missing executable, twelve failed
workers and successful recovery with the same job.
