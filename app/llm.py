import json
import os
from typing import Optional

import anthropic
import openai
from groq import Groq

from app.diff_parser import DiffHunk


REVIEW_PROMPT_SYSTEM = """You are an expert code reviewer. Analyze the provided code diff and return a structured JSON review.

Focus on:
1. **Bugs** - Logic errors, null pointer risks, off-by-one errors, unhandled exceptions
2. **Security** - SQL injection, XSS, hardcoded secrets, improper auth, insecure deserialization
3. **Performance** - N+1 queries, unnecessary loops, memory leaks, blocking I/O
4. **Code Style** - Naming conventions, dead code, overly complex functions, missing error handling

Return ONLY valid JSON, no markdown, no explanation. Schema:
{
  "issues": [
    {
      "line": <int, the new file line number where the issue is>,
      "severity": <"critical" | "warning" | "info">,
      "category": <"bug" | "security" | "performance" | "style">,
      "title": <short title, max 10 words>,
      "body": <detailed explanation with suggested fix, markdown ok>
    }
  ],
  "summary": {
    "verdict": <"approve" | "request_changes" | "comment">,
    "score": <int 0-100, overall quality>,
    "critical_count": <int>,
    "warning_count": <int>,
    "info_count": <int>,
    "overall_feedback": <2-3 sentence summary>
  }
}

Rules:
- Only comment on CHANGED lines (additions marked with +)
- Line numbers must be actual new file line numbers, not diff positions
- If no issues found, return empty issues array with approve verdict
- Be concise but actionable in body
"""


def build_review_prompt(hunk: DiffHunk) -> str:
    return f"""Review this {hunk.language} code diff from file `{hunk.filename}`:

```diff
{hunk.patch}
```

Changed lines start at line {hunk.start_line} in the new file.
Focus only on the added lines (starting with +).
"""


def review_with_claude(hunk: DiffHunk, model: str = "claude-sonnet-4-20250514") -> dict:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    response = client.messages.create(
        model=model,
        max_tokens=2000,
        system=REVIEW_PROMPT_SYSTEM,
        messages=[{"role": "user", "content": build_review_prompt(hunk)}],
    )
    raw = response.content[0].text.strip()
    return json.loads(raw)


def review_with_openai(hunk: DiffHunk, model: str = "gpt-4o") -> dict:
    client = openai.OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": REVIEW_PROMPT_SYSTEM},
            {"role": "user", "content": build_review_prompt(hunk)},
        ],
        max_tokens=2000,
    )
    return json.loads(response.choices[0].message.content)


def review_with_groq(hunk: DiffHunk, model: str = "llama-3.3-70b-versatile") -> dict:
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": REVIEW_PROMPT_SYSTEM},
            {"role": "user", "content": build_review_prompt(hunk)},
        ],
        max_tokens=2000,
    )
    return json.loads(response.choices[0].message.content)


def review_hunk(hunk: DiffHunk) -> Optional[dict]:
    """Review a single diff hunk using the configured LLM provider."""
    provider = os.environ.get("LLM_PROVIDER", "groq").lower()

    try:
        if provider == "groq":
            return review_with_groq(hunk)
        elif provider == "openai":
            return review_with_openai(hunk)
        elif provider == "claude":
            return review_with_claude(hunk)
        elif provider == "both":
            # Claude primary, OpenAI fallback
            try:
                return review_with_claude(hunk)
            except Exception:
                return review_with_openai(hunk)
        else:
            # Default fallback chain: groq → openai → claude
            for fn in (review_with_groq, review_with_openai, review_with_claude):
                try:
                    return fn(hunk)
                except Exception:
                    continue
            return None
    except json.JSONDecodeError as e:
        print(f"[LLM] JSON parse error for {hunk.filename}: {e}")
        return None
    except Exception as e:
        print(f"[LLM] Review failed for {hunk.filename}: {e}")
        return None


def merge_reviews(reviews: list[dict]) -> dict:
    """Merge multiple hunk reviews into a single PR-level review."""
    all_issues = []
    scores = []
    critical = warning = info = 0

    for r in reviews:
        if not r:
            continue
        all_issues.extend(r.get("issues", []))
        s = r.get("summary", {})
        if "score" in s:
            scores.append(s["score"])
        critical += s.get("critical_count", 0)
        warning += s.get("warning_count", 0)
        info += s.get("info_count", 0)

    avg_score = round(sum(scores) / len(scores)) if scores else 100
    verdict = "approve"
    if critical > 0:
        verdict = "request_changes"
    elif warning > 2:
        verdict = "request_changes"
    elif warning > 0:
        verdict = "comment"

    return {
        "issues": all_issues,
        "summary": {
            "verdict": verdict,
            "score": avg_score,
            "critical_count": critical,
            "warning_count": warning,
            "info_count": info,
        },
    }
