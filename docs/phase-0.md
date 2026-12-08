# Phase 0, step by step

**Question:** can a model mark handwritten maths closely enough to a human to build an app on it?

**Time:** about 30 hours over two weeks, most of it writing and marking on paper.
**Cost:** about $11 for all three models by estimate. The run stops at $25.

| Who | Does what |
|---|---|
| You and two friends | Write 100 answers, 33 or 34 each |
| A fourth person | Marks all 100 without knowing who wrote what. About 5 hours |

The fourth person matters most. You wrote some of the answers, so your own marks are not blind.

## 1. Plan

```
rehearse plan me sam kim
```

Use nicknames. This makes `data/plan.csv` and one sheet per writer in `data/sheets/`. Each question
is answered four times: honestly, untidily, with a slip, and with a mistake of method. Nobody who
answers a question honestly sees its solution.

Before friends start, tell them that photos of their handwriting go to Anthropic's API, and that
they can have them deleted. No names on the pages.

## 2. Photograph

Put the photos in `data/photos/`, named after the answer: `A017.jpg`, second page `A017-2.jpg`.

```
rehearse photos
```

This turns, shrinks and checks them, and removes the location that phones store in a photo. For
iPhone HEIC photos run `pip install pillow-heif` first.

## 3. Mark by hand

```
rehearse marking-page lee
```

Send `data/marking/lee.html` to the marker. It is one file that opens in any browser and remembers
the marks. Put the CSV file it saves into `data/marks/`.

**Finish this before step 4**, so that nobody sees what a model thought.

If you can, have a second person mark 30 answers. The report then shows how far two humans differ,
which is the best any model can do. Choose the main marker with `rehearse report --marker lee`.

## 4. Mark by model

Sign in to the Claude API with `ant auth login`, or set `ANTHROPIC_API_KEY`. Then:

```
rehearse mark                           # shows the estimated cost, sends nothing
rehearse mark --limit 3 --yes           # three answers, to see that it works
rehearse mark --yes                     # everything
```

You can interrupt it. A second run sends only what is missing or has changed.

## 5. Talk to students

Eight conversations, see [interviews.md](interviews.md).

## 6. Decide

```
rehearse report
```

| Result | Meaning |
|---|---|
| **GO** | A model is within 8% of the human on average and badly wrong at most 3% of the time, and 5 of 8 students use past papers. Build the app |
| **CHANGE COURSE** | Marking is not good enough. Try typed answers, or self-marking with the scheme |
| **STOP AND RECONSIDER** | Students do not practise this way |
| **NOT YET** | Something is missing. The report says what |

The limits are in `src/rehearse/report.py`. They were set before any data existed. Leave them alone
once you have seen results.

**If you improve the prompt or a scheme after seeing the results**, the same 100 answers no longer
give a fair test of it, because you tuned it to them. Collect about 30 new answers first.
