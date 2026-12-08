"""How closely do two sets of marks agree?"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from rehearse.marks import Marks, score
from rehearse.plan import Planned
from rehearse.questions import Question

BADLY_WRONG = 0.30  # off by more than this share of the question's marks
RESAMPLES = 4000
Interval = tuple[float, float]


@dataclass(frozen=True)
class Compared:
    """One answer, marked by a human (the reference) and by somebody else."""

    planned: Planned
    question: Question
    reference: dict[str, str]
    given: dict[str, str]

    @property
    def difference(self) -> float:
        """Given minus reference, as a share of the question's marks."""
        marks = score(self.question, self.given) - score(self.question, self.reference)
        return marks / self.question.total

    @property
    def badly_wrong(self) -> bool:
        return abs(self.difference) > BADLY_WRONG + 1e-9


@dataclass(frozen=True)
class Summary:
    answers: int
    error: float  # mean absolute difference, as a share of the marks
    error_interval: Interval
    bad: int
    bad_interval: Interval
    bias: float  # positive: more generous than the reference
    agreement: float  # share of steps with the same verdict
    kappa: float  # the same, corrected for chance
    too_generous: float  # share of steps not earned that were given anyway
    too_strict: float  # share of steps earned that were refused
    unreadable: float  # share of steps called unreadable

    @property
    def bad_rate(self) -> float:
        return self.bad / self.answers


def compare(
    reference: Marks, given: Marks, plan: list[Planned], questions: dict[str, Question]
) -> list[Compared]:
    return [
        Compared(p, questions[p.question_id], reference[p.answer_id], given[p.answer_id])
        for p in plan
        if p.answer_id in reference and p.answer_id in given
    ]


def wilson(successes: int, n: int, z: float = 1.96) -> Interval:
    """95% interval for a proportion. Unlike the usual formula it works near 0%."""
    p = successes / n
    centre = p + z**2 / (2 * n)
    spread = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    scale = 1 + z**2 / n
    return max(0.0, float((centre - spread) / scale)), min(1.0, float((centre + spread) / scale))


def mean_interval(values: list[float], groups: list[str], seed: int = 0) -> Interval:
    """95% bootstrap interval for a mean, resampling whole questions.

    Answers to one question share a marking scheme, so they are not independent.
    """
    names = sorted(set(groups))
    index = np.array([names.index(g) for g in groups])
    totals = np.bincount(index, weights=np.array(values), minlength=len(names))
    counts = np.bincount(index, minlength=len(names))
    drawn = np.random.default_rng(seed).integers(0, len(names), (RESAMPLES, len(names)))
    means = totals[drawn].sum(axis=1) / counts[drawn].sum(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(low), float(high)


def _share(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def summarise(compared: list[Compared]) -> Summary:
    errors = [abs(c.difference) for c in compared]
    bad = sum(c.badly_wrong for c in compared)
    verdicts = [(c.reference[s.id], c.given[s.id]) for c in compared for s in c.question.steps]
    earned = [(a == "yes", b == "yes") for a, b in verdicts]
    n = len(earned)
    both, neither = earned.count((True, True)), earned.count((False, False))
    refused, gifted = earned.count((True, False)), earned.count((False, True))
    agreement = (both + neither) / n
    chance = (
        (both + refused) * (both + gifted) + (neither + gifted) * (neither + refused)
    ) / n**2
    return Summary(
        answers=len(compared),
        error=float(np.mean(errors)),
        error_interval=mean_interval(errors, [c.question.id for c in compared]),
        bad=bad,
        bad_interval=wilson(bad, len(compared)),
        bias=float(np.mean([c.difference for c in compared])),
        agreement=agreement,
        kappa=1.0 if chance == 1 else (agreement - chance) / (1 - chance),
        too_generous=_share(gifted, gifted + neither),
        too_strict=_share(refused, refused + both),
        unreadable=_share(sum(b == "unreadable" for _, b in verdicts), n),
    )
