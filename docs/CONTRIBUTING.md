# Contributing Guide

Thank you for your interest in this project! Contributions of any kind are welcome.

## Reporting Bugs

1. First search [Issues](https://github.com/ZhuLinsen/daily_stock_analysis/issues) to confirm the issue hasn't been reported
2. Use the Bug Report template to create a new Issue
3. Provide detailed reproduction steps and environment information

## Feature Suggestions

1. First search Issues to confirm the suggestion hasn't been made
2. Use the Feature Request template to create a new Issue
3. Describe your use case and expected functionality in detail

## Submitting Code

### Development Environment

```bash
# Clone repository
git clone https://github.com/ZhuLinsen/daily_stock_analysis.git
cd daily_stock_analysis

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
```

### Submission Process

1. Fork this repository
2. Create a feature branch: `git checkout -b feature/your-feature`
3. Commit changes: `git commit -m 'feat: add some feature'`
4. Push branch: `git push origin feature/your-feature`
5. Create a Pull Request

### Commit Convention

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: New feature
fix: Bug fix
docs: Documentation update
style: Code formatting (no functional changes)
refactor: Refactoring
perf: Performance optimization
test: Test-related
chore: Build/tooling related
```

Examples:
```
feat: Add DingTalk bot support
fix: Fix 429 rate limit retry logic
docs: Update README deployment instructions
```

### Code Standards

- Python code follows PEP 8
- Functions and classes should have docstrings
- Add comments for important logic
- New features should update related documentation

### CI Automated Checks

After submitting a PR, CI will automatically run the following checks:

| Check | Description | Must Pass |
|--------|------|:--------:|
| backend-gate | `scripts/ci_gate.sh` (py_compile + flake8 critical errors + local core scripts + offline pytest) | Yes |
| docker-build | Docker image build and critical module import smoke | Yes |
| web-gate | Frontend changes trigger `npm run lint` + `npm run build` | Yes (when triggered) |
| network-smoke | Scheduled/manual `pytest -m network` + `test.sh quick` (non-blocking) | No (observational) |

**Run checks locally:**

```bash
# backend gate (recommended)
pip install -r requirements.txt
pip install flake8 pytest
./scripts/ci_gate.sh

# frontend gate (if modifying apps/dsa-web)
cd apps/dsa-web
npm ci
npm run lint
npm run build
```

## Priority Contribution Areas

Check the [Roadmap](README.md#-roadmap) for currently needed features:

- New notification channels (DingTalk, Feishu, Telegram)
- New AI model support (GPT-4, Claude)
- New data source integration
- Bug fixes and performance optimization
- Documentation improvement and translation

## Questions?

If you have any questions, feel free to:
- Create an Issue for discussion
- Check existing Issues and Discussions

Thank you again for your contribution!
