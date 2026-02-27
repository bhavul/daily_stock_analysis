#!/usr/bin/env python3
"""
AI code review script used by GitHub Actions PR Review workflow.
"""
import json
import os
import subprocess
import traceback


MAX_DIFF_LENGTH = 18000
REVIEW_PATHS = [
    '*.py',
    '*.md',
    'README.md',
    'AGENTS.md',
    'docs/**',
    '.github/PULL_REQUEST_TEMPLATE.md',
    'requirements.txt',
    'pyproject.toml',
    'setup.cfg',
    '.github/workflows/*.yml',
    '.github/scripts/*.py',
]


def run_git(args):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Warning: git command failed: {' '.join(args)}")
        print(result.stderr.strip())
        return ''
    return result.stdout.strip()


def get_diff():
    """Get PR diff content for review-relevant files."""
    base_ref = os.environ.get('GITHUB_BASE_REF', 'main')
    diff = run_git(['git', 'diff', f'origin/{base_ref}...HEAD', '--', *REVIEW_PATHS])
    truncated = len(diff) > MAX_DIFF_LENGTH
    return diff[:MAX_DIFF_LENGTH], truncated


def get_changed_files():
    """Get changed file list for review-relevant files."""
    base_ref = os.environ.get('GITHUB_BASE_REF', 'main')
    output = run_git(['git', 'diff', '--name-only', f'origin/{base_ref}...HEAD', '--', *REVIEW_PATHS])
    return output.split('\n') if output else []


def get_pr_context():
    """Read PR title/body from GitHub event payload when available."""
    event_path = os.environ.get('GITHUB_EVENT_PATH')
    if not event_path or not os.path.exists(event_path):
        return '', ''
    try:
        with open(event_path, 'r', encoding='utf-8') as f:
            payload = json.load(f)
        pr = payload.get('pull_request', {})
        return (pr.get('title') or '').strip(), (pr.get('body') or '').strip()
    except Exception:
        return '', ''


def classify_files(files):
    py_files = [f for f in files if f.endswith('.py')]
    doc_files = [f for f in files if f.endswith('.md') or f.startswith('docs/') or f in ('README.md', 'AGENTS.md')]
    ci_files = [f for f in files if f.startswith('.github/workflows/')]
    config_files = [
        f for f in files if f in ('requirements.txt', 'pyproject.toml', 'setup.cfg', '.github/PULL_REQUEST_TEMPLATE.md')
    ]
    return py_files, doc_files, ci_files, config_files


def build_prompt(diff_content, files, truncated, pr_title, pr_body):
    """Build AI review prompt aligned with AGENTS.md requirements."""
    truncate_notice = ''
    if truncated:
        truncate_notice = "\n\n> Warning: The diff is too long and has been truncated. Please review based on visible content and flag uncertain points.\n"

    py_files, doc_files, ci_files, config_files = classify_files(files)

    return f"""You are the PR review assistant for this repository. Based on the changes and PR description, perform a combined "Code + Docs + CI" review.

## PR Information
- Title: {pr_title or '(empty)'}
- Description:
{pr_body or '(empty)'}

## Changed Files Summary
- Python: {len(py_files)}
- Docs/Markdown: {len(doc_files)}
- CI Workflow: {len(ci_files)}
- Config/Template: {len(config_files)}

Changed files:
{', '.join(files)}{truncate_notice}

## Code Changes (diff)
```diff
{diff_content}
```

## Required Review Rules (from repository AGENTS.md)
1. Necessity: Is there a clear problem/business value? Avoid unnecessary refactoring.
2. Traceability: Is there a linked Issue (Fixes/Refs)? If no Issue, is there a stated motivation and acceptance criteria?
3. Type Classification: Does fix/feat/refactor/docs/chore/test match the actual change?
4. Description Completeness: Does it include background, scope, verification commands and results, compatibility risks, and rollback plan?
5. Merge Readiness: Provide Ready / Not Ready verdict with blocking items listed.
6. If user-visible features are involved, check whether README.md and docs/CHANGELOG.md are updated accordingly.

## Review Output Requirements
- Use English.
- Start with a verdict: `Ready to Merge` or `Not Ready`.
- Then provide structured results:
  - Necessity: Pass/Fail + reason
  - Traceability: Pass/Fail + evidence
  - Type: Suggested type
  - Description Completeness: Complete/Incomplete (missing items)
  - Risk Level: Low/Medium/High + key risks
  - Must-fix items (up to 5, by priority)
  - Suggestions (up to 5)
- For issues found, locate the file path and explain the impact.
- If information is insufficient, explicitly state "Cannot confirm based on current diff/PR description".
"""


def review_with_gemini(prompt):
    """Run review with Gemini API."""
    api_key = os.environ.get('GEMINI_API_KEY')
    model = os.environ.get('GEMINI_MODEL') or os.environ.get('GEMINI_MODEL_FALLBACK') or 'gemini-2.5-flash'

    if not api_key:
        print("Error: Gemini API Key not configured (check GitHub Secrets: GEMINI_API_KEY)")
        return None

    print(f"Using model: {model}")

    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=prompt
        )
        print(f"Gemini ({model}) review completed successfully")
        return response.text
    except ImportError as e:
        print(f"Error: Gemini dependency not installed: {e}")
        print("   Please install google-genai: pip install google-genai")
        return None
    except Exception as e:
        print(f"Error: Gemini review failed: {e}")
        traceback.print_exc()
        return None


def review_with_openai(prompt):
    """Run review with OpenAI-compatible API as fallback."""
    api_key = os.environ.get('OPENAI_API_KEY')
    base_url = os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1')
    model = os.environ.get('OPENAI_MODEL', 'gpt-4o-mini')

    if not api_key:
        print("Error: OpenAI API Key not configured (check GitHub Secrets: OPENAI_API_KEY)")
        return None

    print(f"Base URL: {base_url}")
    print(f"Using model: {model}")

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key, base_url=base_url)
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2000,
            temperature=0.3
        )
        print(f"OpenAI-compatible API ({model}) review completed successfully")
        return response.choices[0].message.content
    except ImportError as e:
        print(f"Error: OpenAI dependency not installed: {e}")
        print("   Please install openai: pip install openai")
        return None
    except Exception as e:
        print(f"Error: OpenAI-compatible API review failed: {e}")
        traceback.print_exc()
        return None


def ai_review(diff_content, files, truncated):
    """Run AI review: Gemini first, then OpenAI fallback."""
    pr_title, pr_body = get_pr_context()
    prompt = build_prompt(diff_content, files, truncated, pr_title, pr_body)

    result = review_with_gemini(prompt)
    if result:
        return result

    print("Trying OpenAI-compatible API...")
    result = review_with_openai(prompt)
    if result:
        return result

    return None


def main():
    diff, truncated = get_diff()
    files = get_changed_files()

    if not diff or not files:
        print("No reviewable code/docs/config changes found, skipping AI review")
        summary_file = os.environ.get('GITHUB_STEP_SUMMARY')
        if summary_file:
            with open(summary_file, 'a', encoding='utf-8') as f:
                f.write("## AI Code Review\n\nNo reviewable changes\n")
        return

    print(f"Reviewing files: {files}")
    if truncated:
        print(f"Warning: Diff content truncated to {MAX_DIFF_LENGTH} characters")

    review = ai_review(diff, files, truncated)

    summary_file = os.environ.get('GITHUB_STEP_SUMMARY')

    strict_mode = os.environ.get('AI_REVIEW_STRICT', 'false').lower() == 'true'

    if review:
        if summary_file:
            with open(summary_file, 'a', encoding='utf-8') as f:
                f.write(f"## AI Code Review\n\n{review}\n")

        with open('ai_review_result.txt', 'w', encoding='utf-8') as f:
            f.write(review)

        print("AI review completed")
    else:
        print("Warning: All AI APIs are unavailable")
        if summary_file:
            with open(summary_file, 'a', encoding='utf-8') as f:
                f.write("## AI Code Review\n\nWarning: AI APIs unavailable, please check configuration\n")
        if strict_mode:
            raise SystemExit("AI_REVIEW_STRICT=true and no AI review result is available")


if __name__ == '__main__':
    main()
