# Rehearse

[![CI](https://github.com/bachcodingg/study-app/actions/workflows/ci.yml/badge.svg)](https://github.com/bachcodingg/study-app/actions/workflows/ci.yml)

Solve an exam question on paper, photograph it, and get it marked step by step.

This repository is at **Phase 0**. Before building an app, it tests the one thing the app depends
on: can a model mark handwritten maths closely enough to a human? There are **no results yet**. The
100 answers still have to be written and marked.

## How marking works



Human markers follow exactly the same rules, on a page that hides who wrote each answer.

## Try it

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
| `src/rehearse/` | The code |
| `data/` | Photos, marks and results. Private, never committed |
| `docs/` | The procedure, and the interview guide |
