# Why we moved the sync queue

## What broke first

We'd run the old queue for two years — long enough to stop noticing it. Then the backlog doubled in a week, and nobody could say why.

The first clue was in the logs. Retries, timeouts, and duplicate writes all spiked on the same night. We didn't have a dashboard for any of it, so we built one.

## What we changed

- Moved retries out of the request path.
- Capped each batch at fifty notes.
- Logged every dropped write.

It isn't glamorous work. It's the kind of change you only notice when it's missing — and that's the point.

## What we'd do again

We'd organise the rollout the same way: one region, then three, then all of them. Our colour-coded runbook helped, but the real win was writing down what normal looked like before we touched anything.
