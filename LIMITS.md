# Limits

What a user can set is in the README and in `Options`. This page gives the reason for each number that stands in the code.

## workers-of-a-pool
- Value: 64
- Why: `MaxWorkers`. The pool holds up to three descriptors for each worker: two pipes, and on Linux one more for the process. That makes
  at most 193 with 64 workers. Unless told otherwise, a Mac gives a program 256 and Linux 1024. With more than 64 workers a pool could
  take all descriptors of a program, and its next file would not open.
- At the limit: `Open` and `OpenWith` return `Invalid`. A program may open several pools, for a computer with more than 64 cores.

## longest-wait
- Value: 2147483647
- Why: `MaxMillis`, about 24 days. The call of the system that waits takes a number of milliseconds of 32 bits.
- At the limit: a longer time is `Invalid`. `Forever` has no limit.

## defaults-of-the-options
- Value: 1000, 67108864, 30000
- Why: no limits, because you can change each of them. They are choices, not measurements. 1000 `jobs`: the workers do not run out of
  work between two of your calls, and if you forget to take results, you get `Full` instead of using up the memory. 64 MiB for
  `jobBytes` and `answerBytes`: more is usually a mistake, such as a whole file instead of its name. 30 s for `startLimit`: a worker is
  ready in milliseconds, but a computer with far too much to do can need seconds. 1000 ms for `grace`: enough to end in an orderly way,
  and `Close` does not seem to hang. `timeLimit` is `Forever`, as only you know how long your work takes. 0 `retries`: work that is done
  twice can do harm. 5 `restarts`: one bad start can be chance, six in a row are a mistake in the program.
- At the limit: `Full`, `TooLarge`, `AnswerTooLarge`, `TimedOut` or `NoWorkers` says which one it was.

## large-jobs
- Value: 262144, 1048576, 4194304, 16777216, 67108864, 268435456
- Why: a way around a gap, for now. Oberon cannot write a part of a `BYTES` to a pipe, only of an array, and an array has a fixed length.
  So a job or answer over 64 KiB is copied into the smallest array that it fits in, only while it is sent. With steps of four that is at
  most four times its size. The arena heap clears an array when it uses its memory again, so a message just above a step costs more than
  one just below: up to 1.4 times the time and 1.6 times the memory of the whole pool, measured with 2 workers on Linux. The last size
  is the largest that was worth an array: four times the default of `jobBytes`. A call that writes a part of a `BYTES`, or cuts a piece
  out of one quickly, would make the copies unnecessary.
- At the limit: nothing fails and every result is the same. A larger message, or one for which there is no memory for a copy, is sent in
  blocks of 64 KiB that are filled byte by byte. That takes about five times as long with Oberon 1.2.0, and up to twice as long with 1.3.0.

## blocks
- Value: 65536
- Why: a pipe of Linux holds as much, so a larger block would not go in one write. Each worker has two. A worker sends at most one before
  the others have their turn.
- At the limit: a larger message goes in several blocks.

## pieces-of-a-message
- Value: 2, 40, 8192
- Why: a message arrives in pieces. Each piece that is kept is at least twice as long as the next, so that joining them copies no byte more
  than a few times; 40 of them hold more bytes than any computer has. A part of a block becomes `BYTES` in slices of 8192 bytes, because
  Oberon turns only a whole array into `BYTES` quickly. Smaller slices would leave less of a rest, but there would be more to join.
- At the limit: nothing happens. No message can reach these numbers.

## turns
- Value: 4
- Why: the pool looks at four events for each worker at most before it looks at the clock. Each worker has three things to wait for. Without
  this number workers that always have something to send could keep the pool from noticing that a time is over.
- At the limit: the rest comes in the next turn, at once.

## rows-of-jobs
- Value: 3, 1024
- Why: every job is in three chains: in the order given, with those of the same state, and in one of 1024 rows by its number. `TakeJob` and
  `Cancel` look through one row only. The rows cost 24 KiB for each pool.
- At the limit: with more than 1024 jobs in the pool a row holds more than one. That costs little: to cancel 32,000 waiting jobs from the last
  to the first took 0.12 s in all, and 16,000 took 0.03 s. `Next`, `NextFinished` and `Take` do not search.
- Something else costs more: with Oberon 1.2.0 the default heap is slow when many records are given back in scattered order. To take the
  results of 32,000 jobs by number in such an order took 3 to 12 s, and 16,000 took 0.8 to 4 s. With Oberon 1.3.1 it was 1.6 and 1.1 s,
  with 1.2.0 and `--heap native` 0.8 and 0.4 s. All measured with 2 workers on a busy Mac.

## search-for-the-mark
- Value: 32, 255, 256
- Why: the pool looks for its mark in the file of a program before it starts it. The mark has 21 characters and fits in 32 bytes; the table
  has one entry for each value of a byte.
- At the limit: nothing happens. No input can reach these numbers.

## message-in-explain
- Value: 1000
- Why: `Explain` makes one sentence for people. A longer message of the work would fill the screen.
- At the limit: `Explain` leaves the message out. It is still in `result.answer`, whole.

## header
- Value: 3, 4, 32
- Why: the format of the messages between the pool and its workers. A header has 32 bytes and begins with a mark of four, numbered 0 to 3.
- At the limit: nothing happens. No input can reach these numbers.
