# Workers · bounded process admission and recovery

Phase 4 · @oberon/workers uses Host.Workers and Host.Events. The current Linux implementation in `src/Workers.ob` starts one process per Job. Closing the input pipe ends the request. Each Job embeds 16,384 request bytes and 16,385 response bytes including an overflow probe. Budget the record and host resources even while idle.

## Current client

```oberon
IMPORT W := Workers;
VAR job: W.Job; input, output: ARRAY 16 OF BYTE; rc, n: INTEGER;
BEGIN
  input[0] := 42;
  rc := W.Start(job, "/opt/app/echo", "serve", input, 1);
  IF rc = W.Ok THEN
    REPEAT rc := W.Poll(job, 10) UNTIL rc # W.Pending;
    IF rc = W.Ok THEN rc := W.Result(job, output, n) END
  END
```

Use an installed test helper in place of the example path. Start commits ownership on successful spawn. Continue polling through cancellation and later setup failure. Production loops interleave jobs, enforce an absolute deadline and reap after termination.

## Workers.Pool

- [x] Separate bounded supervisors, session and generation checks, pre-spawn reservation, direct registration with a shared set and cancellable process jobs. See the [contract](README.md#workerspool).
- [x] Exercise refused admission, copied and stale identities, failed registration, exit after output, oversized reply, short destination retry, escalation, reaping and receipt retention in the [public client](tests/pool/src/Main.ob).
- [x] Preserve the standalone Job, shared Linux listener and heap-free refusal clients. Run `./bar record workers behaviour faults` in the ecosystem bar directory.
- [ ] Index jobs and unapplied interest for high fan-out drivers. Measure page overhead and callback cost before changing storage.
- [ ] Test unavailable exit status, failed signals and sustained bidirectional pipe saturation with suitable host fixtures. Persistent helpers need a separately versioned protocol.

## Oberon Patterns

A process result follows the provisional result pattern. A registration revision
also distinguishes two uses of the same endpoint within one live generation.
The client resumes a paused input, then replays its first writable change.
