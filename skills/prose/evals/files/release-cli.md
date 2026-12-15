Write (1) the release notes for ferry 2.3.0 and (2) the `--help` output for `ferry push`. ferry is an open-source CLI that syncs a local folder to S3-compatible storage. Users are developers. Here is what changed since 2.2.4, from the commit log:

- add --dry-run to push (prints the planned uploads and deletes, changes nothing)
- push: --delete now refuses to run when it would remove more than 500 objects unless --force is also given (was: no limit)
- fix: files with non-ASCII names were uploaded with double-encoded keys on Windows (#412)
- config: `endpoint` key renamed to `url`; the old key is read with a deprecation warning until 3.0
- drop support for Node 16
- internal: switch test runner to vitest
- perf: parallel uploads default 4 -> 8, configurable with --jobs

Current flags for push: --delete, --force, --jobs N, --exclude GLOB (repeatable), --profile NAME, --dry-run. Usage: ferry push [options] <local-dir> <bucket>[/prefix]
