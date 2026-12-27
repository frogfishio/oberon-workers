# Changelog

## 1.0.0

- The first version: a pool of worker processes that stay alive, with results in order, as they finish or by number, a bounded queue, time
  limits, cancelling, and new workers for those that die or misbehave.
- `RunOnce` does everything in one call. `FromInt` and `ToInt` turn whole numbers into jobs and answers and back.
