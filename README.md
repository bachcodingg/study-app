# Rehearse

[![CI](https://github.com/bachcodingg/study-app/actions/workflows/ci.yml/badge.svg)](https://github.com/bachcodingg/study-app/actions/workflows/ci.yml)

Solve an exam question on paper, photograph it, and get it marked step by step.

This repository has two parts:

- **Phase 0, the marking test** (`src/rehearse`). It tests the one thing the app depends on: can a
  model mark handwritten maths closely enough to a human? There are **no results yet**. The 100
  answers still have to be written and marked.
- **Phase 1a, the web app** (`backend/`, `frontend/`). Weeks 1 to 3 are built: you can sign in
  by email, install the app on a phone, browse two courses by skill, start any of the 25
  questions, photograph your answer and get marks step by step. Marking by model uses the Phase 0
  marker and stays off until Gate 1 picks a model; until then you mark your answer against the
  scheme. See [docs/deploy.md](docs/deploy.md).

## How marking works

1. A model gets the photo, the question and a marking scheme of small steps.
2. For each step it answers **yes**, **no** or **unreadable** and quotes the deciding line. It never
   gives a number.
3. Code adds up the marks.
4. Code also checks the final answer on its own. If that contradicts the model, the student is asked
   to check.

Human markers follow exactly the same rules, on a page that hides who wrote each answer.

## Try the marking test

Needs Python 3.11 or later.

```
git clone https://github.com/bachcodingg/study-app.git
cd study-app
python -m venv .venv
.venv\Scripts\activate            # Windows; on Mac or Linux: source .venv/bin/activate
pip install -e ".[dev]"

rehearse questions                # the 25 questions
rehearse demo                     # the whole test on invented data, free
pytest
```

| Command | What it does |
|---|---|
| `rehearse plan` | Assigns the 100 answers to writers and makes their sheets |
| `rehearse photos` | Checks and prepares the photos |
| `rehearse marking-page` | Makes the page for blind marking by a person |
| `rehearse mark` | Marks with three Claude models, under a budget. Sends nothing without `--yes` |
| `rehearse report` | Compares the marks and decides: go, change or stop |

The full procedure is in [docs/phase-0.md](docs/phase-0.md).

## What is where

| Path | Contents |
|---|---|
| `questions/` | 25 original questions in calculus and statistics, each with a marking scheme. SymPy recomputes all 24 final answers in the tests; the other question is a proof |
| `src/rehearse/` | The marking test |
| `backend/` | The web app's API: FastAPI, PostgreSQL |
| `frontend/` | The web app: React, installable on a phone |
| `data/` | Photos, marks and results. Private, never committed |
| `docs/` | The marking procedure, the interview guide, and how to run and deploy the app |
