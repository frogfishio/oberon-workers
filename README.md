# @oberon/workers

Runs many independent jobs on all cores. You write one procedure that does one job. The pool starts copies of your own program, hands
them the jobs and gives you the answers in order. A crash costs one job, never your program.

```oberon
(* Count the primes below two million on several processors. The program starts copies of itself and hands them the work in parts. *)
MODULE Main;
IMPORT Workers, Text, Console := IO.Console;

CONST Processes = 4; Parts = 100; Size = 20000;

(* One job, done in a worker: count the primes in one part. *)
PROCEDURE CountPrimes(job: BYTES; VAR answer: BYTES): INTEGER;
VAR first, n, d, count: INTEGER;
BEGIN
  ASSERT(Workers.ToInt(job, first));
  FOR n := first TO first + Size - 1 DO
    d := 2;
    WHILE (d * d <= n) & (n MOD d # 0) DO INC(d) END;
    IF (n >= 2) & (d * d > n) THEN INC(count) END
  END;
  answer := Workers.FromInt(count)
RETURN Workers.Ok
END CountPrimes;

PROCEDURE CountAll;
VAR jobs: ARRAY Parts OF BYTES; results: ARRAY Parts OF Workers.Result; i, count, sum: INTEGER;
BEGIN
  FOR i := 0 TO Parts - 1 DO jobs[i] := Workers.FromInt(i * Size) END;
  ASSERT(Workers.RunOnce(Processes, jobs, Parts, results) = Workers.Ok);
  FOR i := 0 TO Parts - 1 DO ASSERT(Workers.ToInt(results[i].answer, count)); INC(sum, count) END;
  ASSERT(Console.PrintLine(Text.FromInt(sum) + " primes below " + Text.FromInt(Parts * Size)) = 0)
END CountAll;

PROCEDURE main(): INTEGER;
BEGIN
  IF ~Workers.Serve(CountPrimes) THEN CountAll END
RETURN 0
END main;
END Main.
```

It prints `148933 primes below 2000000`, with one worker or with eight.

- `Serve` is the first thing `main` does. In the program that you started it returns `FALSE` at once. In a worker it does job after job
  and returns `TRUE` when there are no more. So there is one program, one `Main` and nothing else to install.
- `RunOnce` starts the workers, runs the jobs and ends the workers. `results[i]` belongs to `jobs[i]`. Look at the status
  that `RunOnce` returns before you read them: if no job ran, for example with 0 workers, `results` is what it was before.
- **Do not print in your work procedure.** Standard output belongs to the pool, and the job becomes `Printed`. To look for a mistake print to
  standard error, or call the procedure directly.
- Jobs and answers are `BYTES`. `FromInt` and `ToInt` are for whole numbers, `Text.Encode` and `Text.Decode` for text.

## Getting started

The commands below use a Unix shell. Gritpack shows you the [Oberon](https://oberonlang.org) compiler licence and asks you to accept it.

```sh
curl -fsSL https://get.gritpack.org/install/gritpack | sh
export PATH="$HOME/.frogfish/gritpack/bin:$PATH"
gritpack install oberon
oberon new primes
cd primes
gritpack add @oberon/workers 1.0.0
gritpack add @oberon/stdlib 1.0.0
```

Put the program above in `src/main.ob` and start it with `oberon run`. It needs Oberon 1.2.0 or later, on Linux or macOS. It was tested with
1.2.0 and 1.3.1, on Linux x86-64 and on a Mac with Apple silicon.

Do not use it on Windows yet: a worker that stops reading could hold up your program there for ever, and `timeLimit` would not end it.

## Is it worth it?

**A job should take a millisecond or more.** Handing it over and getting the answer costs about 0.06 ms on an Apple M1, whatever the job
does. With empty jobs four workers were no faster than one. So put small jobs together, as the example does with 20000 numbers in each.

Measured on a Linux computer with 16 processors that was busy with other work, so an idle one should do better:

| 200 jobs of 5 ms | without a pool | 1 worker | 2 | 4 | 8 | 16 | 32 |
|---|---|---|---|---|---|---|---|
| Milliseconds | 1187 | 1263 | 625 | 407 | 318 | 298 | 256 |

- With jobs of 0.05 and 0.1 ms the pool was slower than the plain loop or no better. From 0.4 ms on it was faster with 4 workers.
- Start with as many workers as the computer has processors. Oberon cannot tell you that number, so you say it. More of them do no harm
  but take memory.
- If jobs differ much in length, give the longest ones first. One long job at the end keeps you waiting while the other workers are idle.

Do you want to wait for many connections or timers at once, not to compute? That is `@oberon/async`.

## Large data

Do not send a large file through the pool. Send which part to read, and let each worker go there:

```oberon
(* In a worker: read part `job` of the file whose name every worker was given. *)
ASSERT(Workers.ToInt(job, part));
ASSERT(Files.OpenRead(file, Workers.Argument()) = IO.Ok);
ASSERT(Files.Seek(file, part * Size) = IO.Ok)
```

[examples/lines](examples/lines/src/Main.ob) is the whole program: it counts the lines of one large file.

If the data exists only in memory, send it as jobs. Both compilers were measured on the same busy computer, one worker, each job sent
back as its answer:

| Size of the job | Oberon 1.2.0 | Oberon 1.3.0 |
|---|---|---|
| 64 KiB | 0.4 ms | 0.3 ms |
| 1 MiB | 11 ms | 10 ms |
| 16 MiB | 419 ms | 210 ms |

## Keep a pool open

`RunOnce` starts new workers each time, which takes some milliseconds. For several arrays of jobs call `Open` once, `Run` for each array and
`Close` at the end.

`Run` takes all jobs in one array. If there are more, give them one by one, and take a result whenever the pool is full:

```oberon
WHILE MoreJobs(job) DO
  status := Workers.Submit(pool, job, id);
  WHILE status = Workers.Full DO
    ASSERT(Workers.Next(pool, result) = Workers.Ok); Use(result);
    status := Workers.Submit(pool, job, id)
  END;
  ASSERT(status = Workers.Ok)   (* otherwise the pool did not take the job *)
END;
status := Workers.Next(pool, result);
WHILE status = Workers.Ok DO Use(result); status := Workers.Next(pool, result) END;
ASSERT(status = Workers.Empty)
```

- `Next` gives the results in the order of the jobs, `NextFinished` whichever is ready first.
- `Take(pool, Workers.InOrder, 100, result)` waits 100 ms at most, and then returns `Pending`.
- `TakeJob(pool, id, result)` gives the result of one job if it is ready. It never waits.
- `Cancel(pool, id)` ends one job. Its result still comes.

The pool has no thread of its own: it hands out jobs and collects answers only while one of its calls runs. If your program works for
long between calls, call `Take(pool, Workers.InOrder, 0, result)` now and then.

**Always call `Close`.** Without it a job that still runs goes on for a while after your program has ended.

## When something goes wrong

Every job gets exactly one result. Look at `result.status`, or print `Workers.Explain(result)`:

| `status` | Meaning | `code` |
|---|---|---|
| `Ok` | `answer` is the answer | 0 |
| `Failed` | your work returned a status other than 0; `answer` is what it left there, such as a message | that status |
| `Lost` | the worker ended during the job: a trap, a failed `ASSERT`, a signal | exit code, or 256 + signal, or 512 if the system did not say |
| `TimedOut` | the job took longer than the option `timeLimit` | 0 |
| `Cancelled` | you cancelled it | 0 |
| `Printed` | your work printed to standard output | 0 |
| `Corrupt` | the worker sent a damaged answer | 0 |
| `AnswerTooLarge` | the answer has more bytes than the option `answerBytes` | its size |
| `NoWorkers` | no worker became ready: `main` does something else before it calls `Serve` | 0 |

A lost job is not run again, because it may already have done something. Set the option `retries` if doing it twice is harmless.
After a loss the worker is replaced, and the other jobs go on.

## What a worker may do

- It must not print to standard output, and not read standard input: both belong to the pool. Standard error is free.
- It has an empty environment. Put what every worker must know into the option `argument`, and read it with `Argument()`. Other users
  of the computer can see it, so keep secrets out.
- It does many jobs, and its module variables keep their values. Do not let answers depend on that.
- A job is copied more than once on its way, and the copies are not erased. Do not put a password or a key into a job.
- If your program dies, idle workers end at once and a busy one after its job. A job that never ends stays behind.

## Options

```oberon
Workers.Defaults(options); options.timeLimit := 5000;
ASSERT(Workers.OpenWith(pool, 4, options) = Workers.Ok)
```

There are options for the size of jobs and answers (64 MiB unless you say otherwise), the length of the queue, time limits, how workers
are ended, and another program as worker. `oberon doc` shows them all, and [LIMITS.md](LIMITS.md) gives the reasons for the numbers.

Each worker takes 128 KiB in your program. A job or answer over 64 KiB is copied once more while it is sent, and putting a large answer
together takes twice its size for a moment. Beyond that a pool holds at most `jobs` jobs with their answers.

## Examples

| | |
|---|---|
| [examples](examples/src/Main.ob) | the program above |
| [examples/files](examples/files/src/Main.ob) | the CRC-32 of every file in a folder and below it, with [@oberon/hash](https://github.com/frogfishio/oberon-hash) |
| [examples/lines](examples/lines/src/Main.ob) | the lines of one large file, counted in parts |
| [examples/pi](examples/pi/src/Main.ob) | pi from 400 million additions, with the same digits for any number of workers |
| [examples/server](examples/server/src/Main.ob) | a TCP server on all cores: the workers share a port. Linux only. |

## How a program finds itself

The pool starts the file under whose name your program was started, or finds that name in `PATH`. It first reads the file, and starts only
a program with a pool in it. If it finds none, `Open` returns `CannotStart`: then give the path in the option `program`. It cannot see
whether the name leads to *another* program with a pool. The path in `program` is not checked.

On Linux it needs version 5.9 or later. On a Mac, foreign code in the same program must not collect child processes while a pool is open, and
a program that inherited an ignored `SIGCHLD` cannot start workers.

## Running the tests

```sh
git clone https://github.com/frogfishio/oberon-workers.git
cd oberon-workers
gritpack sync
oberon run --member tests
oberon run --member tests/big
```

Exit status 0 means that every test passed. Many workers die on purpose, so error messages of theirs appear in between. The tests
leave small files in the folder where you start them, and remove those of the last run when they start again.

`oberon build --member benchmarks -O -o speed && ./speed` measures how fast jobs move and what more workers bring. It takes about a minute.
With Oberon 1.2.0 on a Mac, `-O` also needs `-lSystem`: `oberon build --member benchmarks -O -lSystem -o speed`.

## Licence

MIT, see [LICENSE](LICENSE).
