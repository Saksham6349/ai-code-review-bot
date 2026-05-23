import os
import time

from app.config import load_repo_config, should_ignore_file
from app.diff_parser import extract_hunks_from_files
from app.github_client import get_pr_files, post_review, post_status
from app.llm import merge_reviews, review_hunk


def process_pull_request(pr_data: dict) -> None:
    repo = pr_data["repo"]
    pr_number = pr_data["pr_number"]
    head_sha = pr_data["head_sha"]
    pr_title = pr_data.get("title", "")
    pr_author = pr_data.get("author", "")

    print(f"[Bot] Processing PR #{pr_number} in {repo}")
    start = time.time()

    # Mark PR as pending
    post_status(repo, head_sha, "pending", "AI Code Review in progress...")

    try:
        # Load per-repo config
        config = load_repo_config(repo, head_sha)

        # Override LLM provider from config if set
        if config.get("llm_provider"):
            os.environ["LLM_PROVIDER"] = config["llm_provider"]

        # Fetch changed files
        files = get_pr_files(repo, pr_number)
        max_files = config.get("max_files_per_review", 20)

        # Filter by config
        files = [f for f in files if not should_ignore_file(f.get("filename", ""), config)]
        files = files[:max_files]

        print(f"[Bot] Reviewing {len(files)} files")

        # Parse diffs into hunks
        hunks = extract_hunks_from_files(files)
        print(f"[Bot] Extracted {len(hunks)} hunks")

        if not hunks:
            post_status(repo, head_sha, "success", "No reviewable changes found")
            return

        # Add filename to issues after review (for inline comment routing)
        hunk_reviews = []
        for hunk in hunks:
            result = review_hunk(hunk)
            if result:
                # Attach filename to each issue so GitHub client can route it
                for issue in result.get("issues", []):
                    issue["filename"] = hunk.filename
                hunk_reviews.append(result)

        # Merge all hunk reviews
        final_review = merge_reviews(hunk_reviews)
        overall = final_review["summary"]

        elapsed = round(time.time() - start, 1)
        print(f"[Bot] Review complete in {elapsed}s — verdict: {overall.get('verdict')}")

        # Post to GitHub
        post_review(
            repo=repo,
            pr_number=pr_number,
            commit_sha=head_sha,
            review_data=final_review,
            pr_title=pr_title,
            pr_author=pr_author,
        )

        verdict = overall.get("verdict", "comment")
        status_state = "success" if verdict == "approve" else "failure" if verdict == "request_changes" else "success"
        status_desc = f"Score: {overall.get('score')}/100 · {overall.get('critical_count')} critical, {overall.get('warning_count')} warnings"
        post_status(repo, head_sha, status_state, status_desc)

    except Exception as e:
        print(f"[Bot] Fatal error processing PR #{pr_number}: {e}")
        post_status(repo, head_sha, "error", f"Review failed: {str(e)[:100]}")
        raise
