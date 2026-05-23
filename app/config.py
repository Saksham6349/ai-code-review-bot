import os
from typing import Any

import httpx
import yaml

DEFAULT_CONFIG = {
    "strictness": "medium",       # low | medium | high
    "ignore_paths": [],           # e.g. ["tests/", "migrations/"]
    "ignore_extensions": [],      # e.g. [".md", ".txt"]
    "max_files_per_review": 20,
    "categories": ["bug", "security", "performance", "style"],
    "min_severity": "info",       # info | warning | critical
    "llm_provider": None,         # overrides env var if set
}


def load_repo_config(repo: str, sha: str) -> dict[str, Any]:
    """Fetch .codereview.yml from the target repo at the given commit SHA."""
    token = os.environ.get("GITHUB_TOKEN", "")
    url = f"https://api.github.com/repos/{repo}/contents/.codereview.yml"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github.raw+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        with httpx.Client(timeout=10) as client:
            r = client.get(url, headers=headers, params={"ref": sha})
            if r.status_code == 404:
                return dict(DEFAULT_CONFIG)
            r.raise_for_status()
            user_config = yaml.safe_load(r.text) or {}
            return {**DEFAULT_CONFIG, **user_config}
    except Exception as e:
        print(f"[Config] Failed to load .codereview.yml: {e}")
        return dict(DEFAULT_CONFIG)


def should_ignore_file(filename: str, config: dict) -> bool:
    ignore_paths = config.get("ignore_paths", [])
    ignore_exts = config.get("ignore_extensions", [])

    for path in ignore_paths:
        if filename.startswith(path) or f"/{path}" in filename:
            return True

    for ext in ignore_exts:
        if filename.endswith(ext):
            return True

    return False
