import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class DiffHunk:
    filename: str
    language: str
    start_line: int
    end_line: int
    content: str
    patch: str
    additions: list[tuple[int, str]] = field(default_factory=list)


LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".go": "go",
    ".rb": "ruby",
    ".rs": "rust",
    ".cpp": "cpp",
    ".c": "c",
    ".cs": "csharp",
    ".php": "php",
    ".swift": "swift",
    ".kt": "kotlin",
    ".sh": "bash",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".json": "json",
    ".html": "html",
    ".css": "css",
}

IGNORED_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico",
    ".lock", ".sum", ".mod", ".txt", ".md",
    ".pdf", ".zip", ".tar", ".gz",
}

IGNORED_FILENAMES = {
    "package-lock.json", "yarn.lock", "poetry.lock",
    "Pipfile.lock", "composer.lock", "Cargo.lock",
    "go.sum", "go.mod",
}


def detect_language(filename: str) -> Optional[str]:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return LANGUAGE_MAP.get(ext)


def should_review_file(filename: str) -> bool:
    basename = filename.rsplit("/", 1)[-1]
    if basename in IGNORED_FILENAMES:
        return False
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext in IGNORED_EXTENSIONS:
        return False
    if any(p in filename for p in ["node_modules/", "vendor/", ".min.", "dist/", "build/"]):
        return False
    return True


def parse_patch_hunks(filename: str, patch: str) -> list[DiffHunk]:
    """Parse a unified diff patch into DiffHunk objects with line numbers."""
    if not patch:
        return []

    language = detect_language(filename) or "text"
    hunks = []
    current_lines = []
    current_new_line = 0
    hunk_start = 0
    additions = []

    hunk_header_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

    def flush_hunk():
        if not current_lines:
            return
        content = "\n".join(line[1:] if line and line[0] in ("+", "-", " ") else line
                             for line in current_lines)
        hunks.append(DiffHunk(
            filename=filename,
            language=language,
            start_line=hunk_start,
            end_line=hunk_start + len([l for l in current_lines if not l.startswith("-")]) - 1,
            content=content,
            patch="\n".join(current_lines),
            additions=list(additions),
        ))

    for line in patch.split("\n"):
        m = hunk_header_re.match(line)
        if m:
            flush_hunk()
            current_lines = []
            additions = []
            current_new_line = int(m.group(1))
            hunk_start = current_new_line
            continue

        if line.startswith("+") and not line.startswith("+++"):
            additions.append((current_new_line, line[1:]))
            current_new_line += 1
            current_lines.append(line)
        elif line.startswith("-") and not line.startswith("---"):
            current_lines.append(line)
        else:
            current_new_line += 1
            current_lines.append(line)

    flush_hunk()
    return hunks


def extract_hunks_from_files(files: list[dict]) -> list[DiffHunk]:
    """Extract reviewable hunks from a list of GitHub PR file objects."""
    all_hunks = []
    for f in files:
        filename = f.get("filename", "")
        patch = f.get("patch", "")
        status = f.get("status", "")

        if status == "removed":
            continue
        if not should_review_file(filename):
            continue
        if not patch:
            continue

        hunks = parse_patch_hunks(filename, patch)
        all_hunks.extend(hunks)

    return all_hunks
