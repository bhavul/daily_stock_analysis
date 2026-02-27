## PR Type

- [ ] fix
- [ ] feat
- [ ] refactor
- [ ] docs
- [ ] chore
- [ ] test

## Background And Problem

Please describe the current problem, its scope of impact, and the triggering scenario.

## Scope Of Change

Please list the modules and files modified in this PR.

## Issue Link

One of the following is required:
- `Fixes #<issue_number>`
- `Refs #<issue_number>`
- If no Issue exists, explain the reason and acceptance criteria

## Verification Commands And Results

Please provide the commands you actually ran and the key results (do not just write "tested"):

```bash
# example
./scripts/ci_gate.sh
python -m pytest -m "not network"
```

Key output/conclusions:

## Compatibility And Risk

Please describe any compatibility impact and potential risks (write `None` if not applicable).

## Rollback Plan

Please provide at least one actionable rollback plan (required).

## Checklist

- [ ] I have confirmed this PR has a clear motivation and business value
- [ ] I have provided reproducible verification commands and results
- [ ] I have assessed compatibility and risks
- [ ] I have provided a rollback plan
- [ ] If user-visible changes are involved, I have updated `README.md` and `docs/CHANGELOG.md` accordingly
