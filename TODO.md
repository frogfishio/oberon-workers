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

## Proposed Workers.Pool

```oberon
PROCEDURE Open*(VAR p: Pool; program, argument: STRING;
                parallel, queued, byteLimit: INTEGER): INTEGER;
PROCEDURE Submit*(VAR p: Pool; src: ARRAY OF BYTE; start, count: INTEGER;
                  VAR ticket: INTEGER): INTEGER;
PROCEDURE Turn*(VAR p: Pool; now, budget: INTEGER; VAR completed: INTEGER): INTEGER;
PROCEDURE Take*(VAR p: Pool; ticket: INTEGER; VAR dst: ARRAY OF BYTE;
                VAR written: INTEGER): INTEGER;
```

- [ ] Start with a small fixed array of Jobs plus a bounded FIFO and one approved helper configured at Open through an explicit additional program and argument pair. Reject invalid maxima before allocation. Copy input on successful admission. Full reserves nothing. Keep successful output until Take. NoSpace preserves it. Use stable IDs and round-robin zero-time polls. Never copy live Job records.
- [ ] Record close and reap outcomes separately from the primary failure. Cancel currently overwrites the event-set close status. Exit 512 means status unavailable. Report OutcomeUnknown for a lost child after dispatch. Redispatch only unclaimed jobs unless caller policy explicitly permits replay. Count cancellation complete only after pipes and child are reclaimed.
- [ ] Introduce a persistent framed helper protocol with job ID, length and bounded payload. Split headers across pipe reads. Reject oversized or mismatched replies before publication.
- [x] [Shared Linux listeners](README.md#shared-listeners). Verify both children serve, reap the cancelled worker, keep serving, then close and rebind exclusively on IPv4 and IPv6.

## Acceptance

- [ ] Run `tests/check.py`. With one active and one queued job, reject a third without changing its ticket. Kill the active helper after request delivery. Deliver OutcomeUnknown once, then run the queued job on a replacement.
- [ ] Accept 16,384 bytes, reject 16,385, retry a short Result destination and verify byte identity. Flood stdout while writing stdin and ensure both directions progress. After drain, require no zombies or live pipe handles.
