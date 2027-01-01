# Limits

## frame
- Value: 16384
- Why: Workers.Job is a legacy fixed-frame profile. This is an API design choice, not an OS constraint. Workers.Pool accepts caller-selected budgets.
- At the limit: Larger requests and replies return TooLarge. Removing the fixed profile requires an API and storage change.

## timeout
- Value: 2147483647
- Why: The host wait interface accepts signed 32-bit milliseconds.
- At the limit: Larger timeouts return Invalid.

## port
- Value: 2
- Why: TCP ports are 16 bits and the readiness protocol uses two network-order bytes.
- At the limit: ListenerPort waits until both bytes arrive.

## integer
- Value: 9223372036854775807
- Why: This is the maximum signed 64-bit integer.
- At the limit: New identities return Exhausted; deadline arithmetic saturates.

## pages
- Value: 1024
- Why: Pool stores frames in fixed allocation pages. This controls allocation granularity and does not limit total capacity.
- At the limit: More pages are allocated; each direction has at most 1023 bytes of slack.

## endpoints
- Value: 4
- Why: There are three endpoint constants numbered 1 through 3; array index 0 is unused.
- At the limit: Each endpoint has a separate armed flag.
