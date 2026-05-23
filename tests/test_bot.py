import pytest
from app.diff_parser import (
    detect_language,
    should_review_file,
    parse_patch_hunks,
    extract_hunks_from_files,
)
from app.llm import build_review_prompt, merge_reviews
from app.config import should_ignore_file


# ─── diff_parser tests ───────────────────────────────────────────────

class TestDetectLanguage:
    def test_python(self):
        assert detect_language("main.py") == "python"

    def test_javascript(self):
        assert detect_language("index.js") == "javascript"

    def test_typescript(self):
        assert detect_language("App.tsx") == "typescript"

    def test_java(self):
        assert detect_language("Main.java") == "java"

    def test_unknown(self):
        assert detect_language("Makefile") is None

    def test_yaml(self):
        assert detect_language("docker-compose.yml") == "yaml"


class TestShouldReviewFile:
    def test_python_file(self):
        assert should_review_file("src/main.py") is True

    def test_image_ignored(self):
        assert should_review_file("assets/logo.png") is False

    def test_node_modules_ignored(self):
        assert should_review_file("node_modules/lodash/index.js") is False

    def test_minified_ignored(self):
        assert should_review_file("dist/bundle.min.js") is False

    def test_lock_file_ignored(self):
        assert should_review_file("package-lock.json") is False


class TestParsePatchHunks:
    SAMPLE_PATCH = """\
@@ -1,5 +1,8 @@
 def hello():
-    print("hello")
+    name = input()
+    if name == None:
+        print("hello")
+    return name
 """

    def test_returns_hunks(self):
        hunks = parse_patch_hunks("main.py", self.SAMPLE_PATCH)
        assert len(hunks) >= 1

    def test_correct_filename(self):
        hunks = parse_patch_hunks("app/utils.py", self.SAMPLE_PATCH)
        assert hunks[0].filename == "app/utils.py"

    def test_language_detected(self):
        hunks = parse_patch_hunks("main.py", self.SAMPLE_PATCH)
        assert hunks[0].language == "python"

    def test_additions_extracted(self):
        hunks = parse_patch_hunks("main.py", self.SAMPLE_PATCH)
        added_lines = [line for h in hunks for _, line in h.additions]
        assert any("name" in l for l in added_lines)

    def test_empty_patch(self):
        hunks = parse_patch_hunks("main.py", "")
        assert hunks == []


class TestExtractHunksFromFiles:
    def test_skips_deleted_files(self):
        files = [{"filename": "old.py", "status": "removed", "patch": "@@ -1 +0 @@\n-code"}]
        assert extract_hunks_from_files(files) == []

    def test_skips_missing_patch(self):
        files = [{"filename": "binary.png", "status": "modified", "patch": ""}]
        assert extract_hunks_from_files(files) == []

    def test_extracts_valid_file(self):
        files = [{
            "filename": "app.py",
            "status": "modified",
            "patch": "@@ -1,2 +1,3 @@\n def f():\n-    pass\n+    return 1\n+    # done",
        }]
        hunks = extract_hunks_from_files(files)
        assert len(hunks) >= 1


# ─── LLM prompt tests ────────────────────────────────────────────────

class TestBuildReviewPrompt:
    def test_contains_filename(self):
        from app.diff_parser import DiffHunk
        hunk = DiffHunk(
            filename="src/auth.py",
            language="python",
            start_line=10,
            end_line=20,
            content="...",
            patch="@@ -10,3 +10,5 @@\n+password = '123'\n",
            additions=[(10, "password = '123'")],
        )
        prompt = build_review_prompt(hunk)
        assert "src/auth.py" in prompt
        assert "python" in prompt
        assert "10" in prompt

    def test_contains_patch(self):
        from app.diff_parser import DiffHunk
        hunk = DiffHunk(
            filename="x.js",
            language="javascript",
            start_line=1,
            end_line=3,
            content="var x = eval(input)",
            patch="+var x = eval(input)",
            additions=[(1, "var x = eval(input)")],
        )
        prompt = build_review_prompt(hunk)
        assert "eval" in prompt


class TestMergeReviews:
    def test_approve_no_issues(self):
        reviews = [{"issues": [], "summary": {"verdict": "approve", "score": 95, "critical_count": 0, "warning_count": 0, "info_count": 0}}]
        merged = merge_reviews(reviews)
        assert merged["summary"]["verdict"] == "approve"
        assert merged["summary"]["score"] == 95

    def test_request_changes_on_critical(self):
        reviews = [{
            "issues": [{"severity": "critical", "category": "security", "title": "SQL injection", "body": "..."}],
            "summary": {"verdict": "request_changes", "score": 30, "critical_count": 1, "warning_count": 0, "info_count": 0}
        }]
        merged = merge_reviews(reviews)
        assert merged["summary"]["verdict"] == "request_changes"
        assert merged["summary"]["critical_count"] == 1

    def test_empty_reviews(self):
        merged = merge_reviews([])
        assert merged["summary"]["score"] == 100
        assert merged["issues"] == []

    def test_averages_scores(self):
        reviews = [
            {"issues": [], "summary": {"verdict": "approve", "score": 80, "critical_count": 0, "warning_count": 0, "info_count": 0}},
            {"issues": [], "summary": {"verdict": "approve", "score": 60, "critical_count": 0, "warning_count": 0, "info_count": 0}},
        ]
        merged = merge_reviews(reviews)
        assert merged["summary"]["score"] == 70


# ─── Config tests ─────────────────────────────────────────────────────

class TestShouldIgnoreFile:
    CONFIG = {
        "ignore_paths": ["tests/", "migrations/"],
        "ignore_extensions": [".md"],
    }

    def test_ignores_test_dir(self):
        assert should_ignore_file("tests/test_auth.py", self.CONFIG) is True

    def test_ignores_md(self):
        assert should_ignore_file("README.md", self.CONFIG) is True

    def test_allows_src(self):
        assert should_ignore_file("src/main.py", self.CONFIG) is False

    def test_ignores_migration(self):
        assert should_ignore_file("migrations/0001_initial.py", self.CONFIG) is True
