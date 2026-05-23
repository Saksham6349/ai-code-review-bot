# 🤖 AI Code Review Bot

> A GitHub bot that reviews every pull request automatically using LLMs — posting inline comments for bugs, security issues, performance problems, and style violations. Deploys to Railway in minutes.

---

## Architecture

```
GitHub PR opened/updated
        │
        ▼
GitHub Actions (.github/workflows/review.yml)
        │  sends signed webhook payload
        ▼
FastAPI Server (Railway)
 ├── Verify HMAC signature          [F-01]
 ├── Fetch PR files via GitHub API
 ├── Parse diff → hunks             [F-02]
 ├── Send each hunk to LLM          [F-03]
 │    ├── Anthropic Claude
 │    └── OpenAI GPT (fallback)
 ├── Post inline comments           [F-04]
 ├── Post summary review comment    [F-05]
 └── Update commit status check
```

---

## Features

| ID | Feature | Description |
|----|---------|-------------|
| F-01 | Webhook Listener | FastAPI endpoint with HMAC signature verification |
| F-02 | Diff Extraction | Parses PR diffs into hunks with exact line numbers |
| F-03 | LLM Review | Structured JSON feedback from Claude or GPT-4 |
| F-04 | Inline Comments | Posted at exact changed line numbers |
| F-05 | Summary Comment | Overall score, verdict, and issue counts |
| F-06 | GitHub Actions | No hosted server needed for trigger |
| F-07 | Config File | Per-repo `.codereview.yml` for customization |

**Detects:**
- 🐛 Bugs — null references, unhandled errors, logic flaws
- 🔒 Security — hardcoded secrets, SQL injection, XSS, bad auth
- ⚡ Performance — N+1 queries, blocking I/O, memory leaks
- ✨ Style — dead code, naming, complexity

**Supports:** Python · JavaScript · TypeScript · Java · Go · Ruby · Rust · and more

---

## Setup (under 5 minutes)

### 1. Clone & configure

```bash
git clone https://github.com/yourusername/ai-code-review-bot
cd ai-code-review-bot
cp .env.example .env
# Fill in your keys in .env
```

### 2. Deploy to Railway

```bash
# Install Railway CLI
npm i -g @railway/cli

railway login
railway init
railway up
```

Copy your Railway URL — you'll need it next.

### 3. Configure GitHub

In your **target repository** (the repo you want reviewed):

**Secrets** → `Settings > Secrets and variables > Actions`:
| Secret | Value |
|--------|-------|
| `GITHUB_WEBHOOK_SECRET` | A random string (e.g. `openssl rand -hex 32`) |
| `REVIEW_BOT_URL` | Your Railway URL e.g. `https://bot.railway.app` |

**Token** → Create a [GitHub PAT](https://github.com/settings/tokens) with:
- `repo` (full)
- `pull_requests` (write)

Add it as `GITHUB_TOKEN` in your Railway environment variables.

**Same `GITHUB_WEBHOOK_SECRET`** → add to Railway environment variables too.

### 4. Copy the workflow

Copy `.github/workflows/review.yml` from this repo into your target repo's `.github/workflows/` folder.

### 5. Open a PR

Create or update a pull request — the bot will post inline review comments within ~30 seconds.

---

## Configuration

Add a `.codereview.yml` to the root of any target repo to customize behavior:

```yaml
strictness: medium         # low | medium | high
llm_provider: claude       # claude | openai | both

ignore_paths:
  - tests/
  - migrations/

ignore_extensions:
  - .md

max_files_per_review: 20

categories:
  - bug
  - security
  - performance
  - style

min_severity: info         # info | warning | critical
```

---

## Local Development

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Start server
uvicorn app.main:app --reload --port 8000

# In another terminal, tunnel with ngrok for webhook testing
ngrok http 8000

# Run tests
pytest tests/ -v
```

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GITHUB_TOKEN` | ✅ | PAT with repo + pull_requests write |
| `GITHUB_WEBHOOK_SECRET` | ✅ | Shared secret for HMAC verification |
| `LLM_PROVIDER` | ✅ | `claude`, `openai`, or `both` |
| `ANTHROPIC_API_KEY` | if claude | Anthropic API key |
| `OPENAI_API_KEY` | if openai | OpenAI API key |

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Webhook Server | Python + FastAPI |
| LLM Integration | Anthropic Claude + OpenAI (configurable) |
| GitHub Integration | PyGithub REST API |
| Deployment | Railway + GitHub Actions |
| Testing | pytest |

---

## Success Metrics

- ✅ Bot posts comments within 30 seconds of PR push
- ✅ Catches bugs, security issues, performance problems, style violations
- ✅ Works end-to-end on any public GitHub repository
- ✅ GitHub Actions workflow — no always-on server required
- ✅ Per-repo configuration via `.codereview.yml`

---

## License

MIT
