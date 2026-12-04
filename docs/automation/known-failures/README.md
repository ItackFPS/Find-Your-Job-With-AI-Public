# Known test failures

One file per environment (`windows.txt`, `linux.txt`): the tests that already fail on a clean
`origin/main` there, one test id per line (`<junit classname>::<name>`), `#` comments allowed.
`scripts/compare_failures.py` compares a run against it, so /issue-run never re-runs the suite
on a base copy. Create or update a list only with `--run --update` on a clean `origin/main`,
and commit the change so the owner sees it.
