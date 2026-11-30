"""Metrics of the detector against hand annotations, for a whole grid coefUmbral x seuil.

Matching (match, matchCounts)
    An annotation and a detection pair when |detection - annotation| < tDetect (strict,
    as in Caracteristiques_Detecteur.m), and each one is in at most one pair: a click
    and its echo no longer count as two true positives. TP = pairs, FP = detections
    left alone, FN = annotations left alone.

One run, the whole grid (cellDates, gridCounts)
    Peaks are taken by decreasing amplitude and the zeroing around a peak does not
    depend on the threshold. The candidates of a run at coefUmbral c are therefore
    exactly those of a run at coefRun <= c whose amplitude exceeds c x std of their
    chunk, that is threshold x c / coefRun (threshold is coefRun x std). The level test
    (decision.thresholdRule) and the merge of the channels are then those of the
    detector. A run at the smallest coefUmbral of the grid gives every cell.
    The other parameters (filter, bands, tMinimo, chunkDuration) change the candidates
    themselves: each value needs its own run.
"""
import math

import numpy as np

from nbhf.decision import thresholdRule


# --- matching ------------------------------------------------------------------------

def match(detections, annotations, tDetect):
    """(detectionMatched, annotationMatched): one boolean per date, in the order given.

    Annotations are taken in time order, each one takes the earliest free detection
    within the tolerance. With the same tolerance for every annotation this gives the
    largest possible number of pairs. Taking the nearest detection instead fails in
    buzzes, where the clicks are closer than the tolerance window (ICI under 2 ms
    for a window of 3 ms): an annotation can take the detection of its neighbour.
    """
    detections = np.asarray(detections, dtype=np.float64)
    annotations = np.asarray(annotations, dtype=np.float64)
    detOrder = np.argsort(detections, kind="stable")
    annOrder = np.argsort(annotations, kind="stable")
    d = detections[detOrder].tolist()
    detHit = np.zeros(len(d), dtype=bool)
    annHit = np.zeros(len(annotations), dtype=bool)

    j = 0
    for i, a in enumerate(annotations[annOrder].tolist()):
        # written on the difference d - a, so a pair is exactly |d - a| < tDetect
        while j < len(d) and d[j] - a <= -tDetect:
            j += 1                      # too early for this annotation and the next ones
        if j < len(d) and d[j] - a < tDetect:
            detHit[j] = True
            annHit[i] = True
            j += 1

    detectionMatched = np.empty_like(detHit)
    detectionMatched[detOrder] = detHit
    annotationMatched = np.empty_like(annHit)
    annotationMatched[annOrder] = annHit
    return detectionMatched, annotationMatched


def matchCounts(detections, annotations, tDetect):
    """(tp, fp, fn) of the one-to-one matching."""
    detectionMatched, _ = match(detections, annotations, tDetect)
    tp = int(detectionMatched.sum())
    return tp, len(detectionMatched) - tp, len(annotations) - tp


def scores(tp, fp, fn):
    """(precision, recall, f1), arrays or numbers. NaN where undefined: precision
    without any detection, recall without any annotation, f1 when both are empty."""
    tp, fp, fn = (np.asarray(v, dtype=np.float64) for v in (tp, fp, fn))
    with np.errstate(divide="ignore", invalid="ignore"):
        precision = np.where(tp + fp > 0, tp / (tp + fp), np.nan)
        recall = np.where(tp + fn > 0, tp / (tp + fn), np.nan)
        f1 = np.where(2 * tp + fp + fn > 0, 2 * tp / (2 * tp + fp + fn), np.nan)
    return precision, recall, f1


# --- the decision of the detector, recomputed from a candidate table --------------------

def mergeKeep(dates, tFusion):
    """Which of the dates (sorted, the two channels together) nbhf.fusion.mergeChannels
    keeps, in one pass instead of deleting from a list.

    Same quirks as A: after a deletion the next date is compared with the one after
    the deleted date, not with the kept one (one detection out of two is removed in a
    run of close dates), and the last two dates are never compared.
    """
    dates = list(dates)
    m = len(dates)
    keep = np.ones(m, dtype=bool)
    deleted = 0
    n, current, following = 0, 0, 1     # positions n and n + 1 of the list of A
    while n < m - deleted - 2:
        if abs(dates[following] - dates[current]) < tFusion:
            keep[following] = False
            deleted += 1
            following += 1
        current, following = following, following + 1
        n += 1
    return keep


def sortCandidates(table):
    """The candidate table in the order mergeChannels sorts its rows: date, then channel.
    Any mask taken on it keeps that order, so the cells need no sorting."""
    return table[np.lexsort((table["channel"], table["date"]))]


def cellDates(sortedTable, stereo, coefUmbral, seuil, coefRun, tFusion):
    """Detection dates (after the merge of the channels) that a run at coefUmbral and
    seuil gives, computed from the candidates of a run at coefRun.

    sortedTable: the candidate table of the run at coefRun, through sortCandidates.
    stereo: the file has two channels (the merge only applies then, as in A).
    """
    if coefUmbral < coefRun:
        raise ValueError(f"coefUmbral {coefUmbral} is under the one of the run ({coefRun})")
    kept = sortedTable["amplitude"] > sortedTable["threshold"] * (coefUmbral / coefRun)
    kept &= thresholdRule(sortedTable, seuil)
    dates = sortedTable["date"][kept]
    if stereo:
        dates = dates[mergeKeep(dates.tolist(), tFusion)]
    return dates


def detectionRows(table, mask, stereo, tFusion):
    """Indices of the rows of table that are detections: kept by mask (the decision),
    then by the merge of the channels as mergeChannels does it. Sorted by date."""
    order = np.lexsort((table["channel"], table["date"]))
    rows = order[np.asarray(mask)[order]]
    if stereo:
        rows = rows[mergeKeep(table["date"][rows].tolist(), tFusion)]
    return rows


def gridCounts(table, stereo, annotations, coefUmbrals, seuils, coefRun, tFusion, tDetect):
    """(tp, fp, fn) of one file for every cell: int arrays of shape
    (len(seuils), len(coefUmbrals)), row i for seuils[i], column j for coefUmbrals[j]."""
    sortedTable = sortCandidates(table)
    shape = (len(seuils), len(coefUmbrals))
    tp, fp, fn = (np.zeros(shape, dtype=np.int64) for _ in range(3))
    for i, seuil in enumerate(seuils):
        for j, coef in enumerate(coefUmbrals):
            dates = cellDates(sortedTable, stereo, coef, seuil, coefRun, tFusion)
            tp[i, j], fp[i, j], fn[i, j] = matchCounts(dates, annotations, tDetect)
    return tp, fp, fn


# --- grids -------------------------------------------------------------------------------

def gridValues(start, stop, step, decimals=6):
    """start, start + step, … up to stop included, rounded (0.1 + 0.3 gives 0.4, not
    0.40000000000000002, so the value of a preset is found in the grid)."""
    if step <= 0:
        raise ValueError("the step must be positive")
    if stop < start:
        raise ValueError("the end must not be under the start")
    n = math.floor((stop - start) / step + 1e-9) + 1
    return [round(start + k * step, decimals) for k in range(n)]


def bestCell(f1):
    """(i, j) of the largest f1 (the first one on a tie), None if every value is NaN."""
    f1 = np.asarray(f1, dtype=np.float64)
    if f1.size == 0 or np.all(np.isnan(f1)):
        return None
    i, j = np.unravel_index(int(np.nanargmax(f1)), f1.shape)
    return int(i), int(j)


def paretoFront(recall, precision):
    """Indices (flat) of the points that no other point beats in both recall and
    precision, by increasing recall: the best precision reachable for each recall."""
    recall = np.asarray(recall, dtype=np.float64).ravel()
    precision = np.asarray(precision, dtype=np.float64).ravel()
    valid = np.flatnonzero(~(np.isnan(recall) | np.isnan(precision)))
    # by decreasing recall, then decreasing precision: a point is on the front when its
    # precision beats every point of larger or equal recall
    order = valid[np.lexsort((-precision[valid], -recall[valid]))]
    front = []
    best = -np.inf
    for k in order.tolist():
        if precision[k] > best:
            front.append(k)
            best = precision[k]
    return front[::-1]
