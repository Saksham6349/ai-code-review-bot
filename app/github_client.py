import os
from typing import Optional

import httpx

GITHUB_API = "https://api.github.com"
SEVERITY_EMOJI = {
    "critical": "🚨",
    "warning": "⚠️",
    "info": "💡",
}
CATEGORY_EMOJI = {
    "bug": "🐛",
    "security": "🔒",
    "performance": "⚡",
    "style": "✨",
}
VERDICT_EMOJI = {
    "approve": "✅",
    "request_changes": "❌",
    "comment": "💬",
}


def get_headers() -> dict:
    token = os.environ["GITHUB_TOKEN"]
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def get_pr_files(repo: str, pr_number: int) -> list[dict]:
    url = f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}/files"
    with httpx.Client() as client:
        r = client.get(url, headers=get_headers(), params={"per_page": 100})
        r.raise_for_status()
        return r.json()


def get_pr_head_sha(repo: str, pr_number: int) -> str:
    url = f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}"
    with httpx.Client() as client:
        r = client.get(url, headers=get_headers())
        r.raise_for_status()
        return r.json()["head"]["sha"]


def build_inline_comment_body(issue: dict) -> str:
    sev = issue.get("severity", "info")
    cat = issue.get("category", "style")
    title = issue.get("title", "Issue found")
    body = issue.get("body", "")

    sev_badge = f"{SEVERITY_EMOJI.get(sev, '💡')} **{sev.upper()}**"
    cat_badge = f"{CATEGORY_EMOJI.get(cat, '📝')} `{cat}`"

    return f"{sev_badge} &nbsp; {cat_badge}\n\n**{title}**\n\n{body}\n\n---\n*AI Code Review Bot*"


def build_summary_body(summary: dict, pr_title: str, pr_author: str, provider: str) -> str:
    verdict = summary.get("verdict", "comment")
    score = summary.get("score", 0)
    critical = summary.get("critical_count", 0)
    warning = summary.get("warning_count", 0)
    info = summary.get("info_count", 0)
    feedback = summary.get("overall_feedback", "")

    verdict_label = verdict.replace("_", " ").title()
    v_emoji = VERDICT_EMOJI.get(verdict, "💬")

    score_bar = "█" * (score // 10) + "░" * (10 - score // 10)

    return f"""## {v_emoji} AI Code Review — {verdict_label}

> **PR**: {pr_title}  
> **Author**: @{pr_author}  
> **LLM Provider**: `{provider}`

---

### 📊 Quality Score: {score}/100
`{score_bar}` {score}%

| Category | Count |
|----------|-------|
| 🚨 Critical | {critical} |
| ⚠️ Warnings | {warning} |
| 💡 Info | {info} |

---

### 📝 Overall Feedback
{feedback}

---
*Powered by AI Code Review Bot · [View docs](https://github.com)*
"""


def post_review(
    repo: str,
    pr_number: int,
    commit_sha: str,
    review_data: dict,
    pr_title: str = "",
    pr_author: str = "",
) -> Optional[dict]:
    """Post a full PR review with inline comments and a summary."""
    provider = os.environ.get("LLM_PROVIDER", "claude")
    summary = review_data.get("summary", {})
    issues = review_data.get("issues", [])

    # Build inline comment objects for GitHub Review API
    comments = []
    for issue in issues:
        line = issue.get("line")
        filename = issue.get("filename")
        if not line or not filename:
            continue
        comments.append({
            "path": filename,
            "line": line,
            "side": "RIGHT",
            "body": build_inline_comment_body(issue),
        })

    verdict = summary.get("verdict", "comment")
    github_event = {
        "approve": "APPROVE",
        "request_changes": "REQUEST_CHANGES",
        "comment": "COMMENT",
    }.get(verdict, "COMMENT")

    summary_body = build_summary_body(summary, pr_title, pr_author, provider)

    payload = {
        "commit_id": commit_sha,
        "body": summary_body,
        "event": github_event,
        "comments": comments,
    }

    url = f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}/reviews"
    with httpx.Client(timeout=30) as client:
        r = client.post(url, headers=get_headers(), json=payload)
        if r.status_code not in (200, 201):
            print(f"[GitHub] Review post failed: {r.status_code} {r.text}")
            return None
        return r.json()


def post_status(repo: str, sha: str, state: str, description: str) -> None:
    """Post a commit status check."""
    url = f"{GITHUB_API}/repos/{repo}/statuses/{sha}"
    payload = {
        "state": state,
        "description": description[:140],
        "context": "ai-code-review-bot",
    }
    with httpx.Client() as client:
        client.post(url, headers=get_headers(), json=payload)
