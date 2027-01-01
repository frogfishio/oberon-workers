# @oberon/workers

One process per job. The parent uses Host.Workers and
Host.Events. Independent jobs can run on separate cores. The caller owns
the admission limit, scheduling, timeouts and any retry policy. There is
no implicit respawn or shared memory.

## Workers.Pool

Use `Workers.Pool` when a driver already owns a
Host.Events set. The pool client in the repository shows two
supervisors, shared readiness, cancellation and result collection.
Each accepted job gets a fresh process. There is no waiting queue, automatic
retry, internal wait or dependency on Async.

Keep a zero-initialized Supervisor in place and pass it by VAR. Never copy a
live owner. A Job is a copyable identity. Every Open gets a new session and
every successful Submit gets a new generation, including after slot reuse.
Stale covers old sessions, foreign jobs, old registrations and retired jobs.
Identity exhaustion returns Exhausted. One cooperative thread drives the
instances. The only shared state is the monotonic session issuer.

### Admission and memory

Open takes a Config with trusted program and argument strings, positive
parallelism, requestLimit, replyLimit, bytes and grace. All limits except
parallelism may be zero. Times are monotonic nanoseconds. Use one clock per
supervisor. Sample it with Advance before registrations so cleanup on Apply
failure has a current time origin.

Submit takes a byte array, start, count, maximum reply length and an output
Job. It snapshots the exact input range before spawning. Invalid covers bad
ranges. TooLarge means the request can never fit. Full means occupied slots
or reserved payload bytes prevent admission right now. NoMemory or Failed
before spawn leaves the output Job and existing reservations unchanged.

The bytes limit charges input length plus maximum reply length until Take
or Discard. It bounds payload, not RSS. Each admitted job also owns one
record, up to three checked handles and separate input and output page
chains. Each chain rounds up to 1 KiB pages, limiting slack to 1,023 bytes
per direction and allowing small frames without allocating the configured
maximum for every idle lane. Empty chains allocate no pages. An extra-byte
probe uses one local byte. All fallible page allocations precede spawn.

### Driving and settling

| Call after the supervisor | What the owner does |
| --- | --- |
| Interest(change) | Obtain one unapplied Change for Input, Output or Exit. Empty means no registration is due. |
| Apply(change, set, cookie) | Supply the same borrowed set for the attachment and a fresh positive cookie. Retain the unmodified Change alongside that cookie. Failed starts cleanup. The job remains owned. |
| Service(change, now, budget) | Dispatch a matching notification. The Change carries the job, endpoint and revision. One call attempts at most one nonblocking transfer up to the positive byte budget and checks for exit. Ignore Stale. |
| Advance(now, budget) | Service up to this many entries round-robin, even without readiness. Reaping continues after cancellation or failed registration. |
| Inspect(now, state) | Read the State ledger, immediate work and nearest escalation deadline. Never denotes no timer. Keep advancing while immediate is true. |
| Status(job, progress) | Check the Progress record for sent and received counts, pause, stop and completion. |
| Cancel(job, now) | Request termination once and close the pipes. Repeated requests preserve the first deadline. Busy means already settled. |
| Take(job, dst, start, count, receipt) | Pending while running. NoSpace leaves both outputs untouched. Ok consumes one terminal Receipt. Only an Ok outcome copies bytes. |
| Discard(job) | Consume a finished result without copying. |
| Shutdown(now) and Close() | Stop admission, request cancellation and continue servicing. Close returns Busy until all results are collected or discarded. Repeated close returns Closed. |

After termination is requested the supervisor asks for a hard kill at grace
expiry if the child remains unreaped. Zero grace explicitly requests both
signals immediately. Neither signal establishes death. Always check the
final receipt. The escalated flag records the attempt. Registration, signal
and cleanup errors are independent of the result. Child status 512 means
the platform collected the child without an available exit code. Successful
output requires full input, EOF within the limit, no transport failure and
exit zero. A nonzero exit or uncertain transport yields Unknown, an extra
byte yields TooLarge, and a requested cancellation yields Cancelled when
it wins. No terminal receipt is available until final collection and pipe
closure.

SubmitPaused adds a prefix length before the output Job. It snapshots the
whole input and suspends writing after that prefix. Use Preview to inspect
provisional response frames, then Resume to arm the suffix with a new input
revision. Keep framing and validation in the application. Ordinary Submit
has no handshake.

The current supervisor uses a circular list. Admission and removal link
one record. Identity lookup, Interest, Inspect and Shutdown can scan the
admitted jobs. Advance retains its position across calls. Choose explicit
driver budgets and account for synchronous process creation.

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

The native listener client in the repository starts two children, checks both replies, cancels one, serves through the survivor and releases the port.

## Getting started

Install the compiler and package:

```sh
curl -fsSL https://get.gritpack.org/install/gritpack | sh
export PATH="$HOME/.frogfish/gritpack/bin:$PATH"
gritpack install oberon
gritpack add @oberon/workers '=0.1.0'
```

This package requires compiler-provided Host modules, managed STRING support, and the pinned `@oberon/stdlib` 1.0.0 dependency. The compiler and runtime must support process creation, nonblocking pipes and readiness events; on Linux, worker processes need Linux 5.9 or later. Shared listeners also require SO_REUSEPORT and network access, so `Workers.ListenShared` fails on Windows. The Windows runtime has no termination request either: a cancelled `Workers.Pool` job that does not stop by itself ends there with the hard kill at grace expiry. Use trusted executable paths and arrange permissions for the child process.

## Example

This client sends three bytes to `/bin/cat` and checks the echoed result. It requires that executable on the host and is also available as `examples/src/Main.ob`.

The program prints `cat` on success.

```oberon
(* SPDX-FileCopyrightText: Copyright (C) Alexander R. Croft *)
(* SPDX-License-Identifier: MIT *)
MODULE Main;
IMPORT W := Workers, IO, C := IO.Console;
VAR job: W.Job; response: ARRAY 3 OF BYTE; status, turns, written: INTEGER;
PROCEDURE Equal(a, b: ARRAY OF BYTE): BOOLEAN;
VAR i: INTEGER; same: BOOLEAN;
BEGIN
  same := LEN(a) = LEN(b);
  i := 0;
  WHILE same & (i < LEN(a)) DO
    same := a[i] = b[i]; INC(i)
  END
RETURN same END Equal;
PROCEDURE main(): INTEGER;
BEGIN
  ASSERT(W.Start(job, "/bin/cat", "-", "cat"::bytes, LEN("cat"::bytes)) = W.Ok);
  REPEAT
    status := W.Poll(job, 10); INC(turns)
  UNTIL (status # W.Pending) OR (turns = 1000);
  ASSERT(status = W.Ok);
  ASSERT(W.Result(job, response, written) = W.Ok);
  ASSERT((written = LEN("cat"::bytes)) & Equal(response, "cat"::bytes));
  ASSERT(C.PrintLine("cat") = IO.Ok)
RETURN 0 END main;
END Main.
```

## Running the tests

```sh
git clone https://github.com/frogfishio/oberon-workers
cd oberon-workers
gritpack sync
oberon run --member tests
```

## Verification

The test clients exercise the public contracts.

The native client uses real processes and local IPv4 and IPv6 sockets; it tests input snapshots, bounded results, failure, cancellation, recovery and shared listener readiness.

## Learn more

See [oberonlang.org](https://oberonlang.org) for the language reference.

## Licence

MIT, copyright Alexander R. Croft, published by Frogfish LLC. See [LICENSE](LICENSE).

Once `Status` reports `finished`, its `outcome` and exit `status` let a
driver settle an observation event before the owner collects the bytes.
Only collection or explicit discard returns the reserved credit.
