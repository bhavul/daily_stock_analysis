# AGENTS.md

This file defines the unified behavioral guidelines for development, Issue analysis, and PR review in this repository.

## 1. General Collaboration Principles

- Language & Stack: Python 3.10+, follow the existing repository architecture and directory boundaries.
- Configuration Constraints: Use `.env` uniformly (see `.env.example`).
- Code Quality: Prioritize runnability, regression verifiability, and traceability (clear logs/error messages).
- Style Constraints:
  - Line width 120
  - `black` + `isort` + `flake8`
  - Critical changes must at least pass syntax checking (`py_compile`) or corresponding test verification.
  - New or modified code comments must be in English.
- Git Constraints:
  - Do not execute `git commit` without explicit confirmation.
  - Do not add `Co-Authored-By` to commit messages.
  - All subsequent commit messages must be in English.

## 2. Issue Analysis Principles

Each Issue must first answer 3 questions:

1. Is it Reasonable?
- Does it describe a real impact (functional error, data error, performance/stability issue, experience degradation)?
- Is there verifiable evidence (logs, screenshots, reproduction steps, version info)?
- Is it related to the project goals (stock analysis, data sources, notifications, API/WebUI, deployment pipeline)?

2. Is it a Valid Issue?
- It belongs to one of: defect/missing feature/regression/documentation error, not a pure inquiry or environment misuse.
- It can be attributed to the repository's responsibility boundary; if it's a third-party service fluctuation, determine whether the repository side needs a fallback.
- If it's a usage question, it should be converted to documentation improvement or FAQ, not a code defect.

3. Is it Easy to Resolve? (Solvability)
- Can it be stably reproduced?
- Are dependencies controllable (third-party APIs, network, permissions, keys)?
- Change scope and risk level (low/medium/high).
- Is there a temporary mitigation plan (degradation, fallback, toggle, retry, rollback strategy)?

### Issue Conclusion Template

- Conclusion: `Valid / Partially Valid / Invalid`
- Classification: `bug / feature / docs / question / external`
- Priority: `P0 / P1 / P2 / P3`
- Difficulty: `easy / medium / hard`
- Recommendation: `Fix immediately / Schedule fix / Clarify in docs / Close`

## 3. PR Analysis Principles

Each PR should be reviewed in the following order:

1. Necessity
- Does it solve a clear problem or provide clear business value?
- Does it avoid "refactoring for the sake of refactoring"?

2. Traceability
- Is it linked to a corresponding Issue (recommended: `Fixes #xxx` or `Refs #xxx`)?
- If no Issue exists, the PR description must provide motivation, scenarios, and acceptance criteria.

3. Type Determination
- Clearly label: `fix / feat / refactor / docs / chore / test`.
- For "fix/bug" PRs: must explain the original problem, root cause, fix point, and regression risk.

4. Description Completeness
- Must include:
  - Background and problem
  - Change scope (which modules were modified)
  - Verification method and results (commands, key output)
  - Compatibility and breaking change notes (if any)
  - Rollback plan (at least one sentence)
  - For issue fixes: explicitly state the closing statement in the PR description (e.g., `Fixes #241` / `Closes #241`)

5. Merge Readiness
- Ready to Merge conditions:
  - Clear and necessary objective
  - Has an Issue or equivalent quality problem description
  - Changes are consistent with description, no hidden side effects
  - Key verifications passed (syntax/tests/critical paths)
  - No blocking risks (security, data corruption, obvious performance regression)
- Not Ready conditions:
  - Incomplete description, cannot confirm motivation and impact
  - No verification evidence
  - Introduces obvious risks without rollback strategy
  - Unrelated to repository direction or duplicate implementation

## 4. Delivery and Release Synchronization Principles

- After feature development or bug fixes are completed, documentation must be updated simultaneously:
  - `README.md` (user-visible capabilities, usage instructions, configuration changes)
  - `docs/CHANGELOG.md` (version change records, impact scope, compatibility notes)
- Release semantics must match the scale of changes, add corresponding tags in the commit message:
  - `#patch`: fixes, minor changes
  - `#minor`: new usable features, backward compatible
  - `#major`: breaking changes or major architectural adjustments
  - `#skip` / `#none`: explicitly do not trigger automatic version tagging
- If the change resolves an existing issue, the PR description must declare closing that issue (`Fixes #xxx` / `Closes #xxx`) to avoid leaving the issue hanging after the fix is complete.

## 5. Recommended Review Output Format

### Issue Review Output

- `Is it reasonable`: Yes/No + Reason
- `Is it an issue`: Yes/No + Reason
- `Is it easy to resolve`: Yes/No + Difficulties
- `Recommended action`: Fix/Schedule/Document/Close

### PR Review Output

- `Necessity`: Pass/Fail
- `Has corresponding issue`: Yes/No (number)
- `PR type`: fix/feat/...
- `Description completeness`: Complete/Incomplete (missing items)
- `Ready to merge`: Yes/No + Required changes

## 6. Quick Check Commands (Optional)

```bash
./test.sh syntax
python -m py_compile main.py src/*.py data_provider/*.py
flake8 main.py src/ --max-line-length=120
```
