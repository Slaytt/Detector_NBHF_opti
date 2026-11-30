"""nbhf.calibration: one-to-one matching, and the grid coefUmbral x seuil from one run.

There is no Octave reference for this part (Caracteristiques_Detecteur.m does not pair
one to one). The tests check the properties the method rests on.

Criteria:
  - matching: built cases (a doublet in the tolerance, a buzz with an ICI of 1 ms,
    a detection exactly at tDetect, empty lists), and the greedy pass gives the largest
    number of pairs (checked against an assignment solver on random cases);
  - mergeKeep keeps exactly what nbhf.fusion.mergeChannels keeps;
  - subset: the candidates of a run at coefUmbral c are those of a run at a smaller
    coefUmbral filtered on amplitude > threshold x c / coefRun, and every cell of the
    grid gives the detections of a run made directly with its parameters;
  - detectionRows finds in the candidate table the detections of the run (dates and
    channels of the merge);
  - FitzRoy: Res of A against reference_FitzRoy.txt gives TP 200, FP 177, FN 39
    (vault note "Métriques FitzRoy"), and so does the cell (9, 0.4) of a grid run at 6.

    launch test :
        .venv/bin/python -m pytest tests/test_calibration.py
"""
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import linear_sum_assignment

from nbhf.annotations import readAnnotations
from nbhf.calibration import (
    bestCell, cellDates, detectionRows, gridCounts, gridValues, match, matchCounts, mergeKeep,
    paretoFront, scores, sortCandidates,
)
from nbhf.detector import Detector
from nbhf.fusion import mergeChannels
from nbhf.parameters import Parameters

HERE = Path(__file__).resolve().parent
EQ = HERE.parent / "research" / "jeu_equivalence"
WAV_DIR = EQ / "wav"
MONO = WAV_DIR / "6209.260514052458.wav"
STEREO = WAV_DIR / "FichierTest_FitzRoy.wav"
REFERENCE = EQ / "annotations" / "reference_FitzRoy.txt"
RES_FITZROY = EQ / "references_A_v2" / "Res_FichierTest_FitzRoy.txt"
T = 0.0015

needWavs = pytest.mark.skipif(not (MONO.exists() and STEREO.exists()),
                              reason="missing wav files in research/jeu_equivalence/wav")


# --- matching ------------------------------------------------------------------------

def test_empty_lists():
    assert matchCounts([], [], T) == (0, 0, 0)
    assert matchCounts([1.0, 2.0], [], T) == (0, 2, 0)
    assert matchCounts([], [1.0, 2.0, 3.0], T) == (0, 0, 3)


def test_doublet_counts_once():
    # a click and its echo 0.8 ms later: one true positive, one false alarm
    assert matchCounts([1.0, 1.0008], [1.0002], T) == (1, 1, 0)
    detectionMatched, annotationMatched = match([1.0, 1.0008], [1.0002], T)
    assert detectionMatched.tolist() == [True, False] and annotationMatched.tolist() == [True]


def test_buzz_where_the_nearest_detection_fails():
    # ICI of 1 ms: the nearest detection of both annotations is 0.0008, so "nearest"
    # would pair one of them only; the greedy pass pairs both
    annotations = [0.0, 0.001]
    detections = [0.0008, 0.0021]
    assert matchCounts(detections, annotations, T) == (2, 0, 0)


def test_strict_tolerance():
    # binary fractions, so the differences are exact
    assert matchCounts([1.5], [1.0], 0.5) == (0, 1, 1)
    assert matchCounts([0.5], [1.0], 0.5) == (0, 1, 1)
    assert matchCounts([1.25], [1.0], 0.5) == (1, 0, 0)
    assert matchCounts([0.75], [1.0], 0.5) == (1, 0, 0)


def test_order_given_does_not_matter():
    rng = np.random.default_rng(1)
    detections = np.sort(rng.uniform(0, 1, 50))
    annotations = np.sort(rng.uniform(0, 1, 40))
    expected = matchCounts(detections, annotations, 0.01)
    p, q = rng.permutation(50), rng.permutation(40)
    assert matchCounts(detections[p], annotations[q], 0.01) == expected
    detectionMatched, annotationMatched = match(detections[p], annotations[q], 0.01)
    sortedMatched, _ = match(detections, annotations, 0.01)
    assert np.array_equal(detectionMatched, sortedMatched[p])
    assert annotationMatched.sum() == expected[0]


def test_greedy_gives_the_largest_matching():
    rng = np.random.default_rng(7)
    for _ in range(300):
        detections = rng.uniform(0, 0.02, rng.integers(0, 12))
        annotations = rng.uniform(0, 0.02, rng.integers(0, 12))
        allowed = np.abs(detections[:, None] - annotations[None, :]) < T
        if allowed.size:
            rows, cols = linear_sum_assignment(-allowed.astype(float))
            best = int(allowed[rows, cols].sum())
        else:
            best = 0
        assert matchCounts(detections, annotations, T)[0] == best


def test_scores():
    precision, recall, f1 = scores(200, 177, 39)
    assert precision == pytest.approx(200 / 377) and recall == pytest.approx(200 / 239)
    assert f1 == pytest.approx(2 * 200 / (2 * 200 + 177 + 39))
    precision, recall, f1 = scores(np.array([0, 0, 0]), np.array([0, 5, 0]), np.array([0, 0, 4]))
    assert np.isnan(precision[0]) and np.isnan(recall[0]) and np.isnan(f1[0])
    assert precision[1] == 0 and np.isnan(recall[1]) and f1[1] == 0
    assert np.isnan(precision[2]) and recall[2] == 0 and f1[2] == 0


# --- grids, best cell, front ------------------------------------------------------------

def test_grid_values():
    assert gridValues(6, 12, 1) == [6, 7, 8, 9, 10, 11, 12]
    seuils = gridValues(0.2, 0.9, 0.1)
    assert len(seuils) == 8 and 0.4 in seuils and seuils[-1] == 0.9
    assert gridValues(0.6, 0.9, 0.05) == [0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9]     # the grid of the script
    assert gridValues(1, 1, 0.5) == [1]
    assert gridValues(1, 2.2, 0.5) == [1, 1.5, 2]
    with pytest.raises(ValueError):
        gridValues(2, 1, 0.5)
    with pytest.raises(ValueError):
        gridValues(1, 2, 0)


def test_best_cell_and_front():
    f1 = np.array([[0.2, np.nan], [0.7, 0.7]])
    assert bestCell(f1) == (1, 0)
    assert bestCell(np.full((2, 2), np.nan)) is None
    recall = np.array([0.5, 0.6, 0.6, 0.9, 0.4])
    precision = np.array([0.9, 0.8, 0.85, 0.5, 0.8])
    assert paretoFront(recall, precision) == [0, 2, 3]


# --- the merge of the channels, without deleting from a list ----------------------------

def _mergedByA(dates1, dates2, tFusion):
    return mergeChannels(dates1, dates2, tFusion)[:, 0]


def test_merge_keep_is_merge_channels():
    rng = np.random.default_rng(3)
    for _ in range(200):
        n1, n2 = rng.integers(0, 30, 2)
        # many close dates: runs of 2, 3, 4 dates closer than tFusion
        dates1 = np.round(rng.uniform(0, 0.02, n1), 5)
        dates2 = np.round(rng.uniform(0, 0.02, n2), 5)
        rows = sorted([(float(d), 1) for d in dates1] + [(float(d), 2) for d in dates2])
        dates = [d for d, _ in rows]
        kept = np.array(dates)[mergeKeep(dates, 0.0005)] if dates else np.zeros(0)
        assert np.array_equal(kept, _mergedByA(dates1, dates2, 0.0005))


# --- one run, the whole grid -------------------------------------------------------------

def _keys(table):
    return set(zip(table["chunk"].tolist(), table["channel"].tolist(), table["ix"].tolist()))


@needWavs
@pytest.mark.parametrize("path", [MONO, STEREO], ids=["mono", "stereo"])
def test_candidates_of_a_larger_coef_are_a_subset(path):
    low = Detector(Parameters(coefUmbral=6)).detectFile(path).table
    for coef in (7.5, 9, 12):
        direct = Detector(Parameters(coefUmbral=coef)).detectFile(path)
        kept = low[low["amplitude"] > low["threshold"] * (coef / 6)]
        assert _keys(kept) == _keys(direct.table), coef
        # and every cell of the grid is a run made directly with its parameters
        stereo = direct.dates2 is not None
        for seuil in (0.4, 0.7):
            run = direct if seuil == 0.4 else Detector(Parameters(coefUmbral=coef, seuil=seuil)).detectFile(path)
            dates = cellDates(sortCandidates(low), stereo, coef, seuil, 6, Parameters().tFusion)
            assert np.array_equal(dates, run.merged[:, 0]), (coef, seuil)


@needWavs
def test_coef_under_the_run_is_refused():
    table = Detector(Parameters(coefUmbral=9)).detectFile(MONO).table
    with pytest.raises(ValueError):
        cellDates(sortCandidates(table), False, 8, 0.4, 9, 0.0005)


@pytest.mark.skipif(not (RES_FITZROY.exists() and REFERENCE.exists()), reason="FitzRoy files missing")
def test_fitzroy_one_to_one():
    reference = readAnnotations(REFERENCE)
    detections = np.loadtxt(RES_FITZROY)[:, 0]
    assert len(detections) == 377 and len(reference) == 239
    assert matchCounts(detections, reference, T) == (200, 177, 39)
    # the many-to-one matching of the script: 212 detections "correct", 200 clicks found
    hits = np.abs(detections[:, None] - reference[None, :]) < T
    assert int(hits.any(axis=1).sum()) == 212 and int(hits.any(axis=0).sum()) == 200


@needWavs
@pytest.mark.skipif(not REFERENCE.exists(), reason="reference_FitzRoy.txt missing")
def test_fitzroy_grid_from_one_run():
    reference = readAnnotations(REFERENCE)
    table = Detector(Parameters(coefUmbral=6)).detectFile(STEREO).table
    coefs, seuils = gridValues(6, 12, 1), gridValues(0.2, 0.9, 0.1)
    tp, fp, fn = gridCounts(table, True, reference, coefs, seuils, 6, 0.0005, T)
    i, j = seuils.index(0.4), coefs.index(9)
    assert (tp[i, j], fp[i, j], fn[i, j]) == (200, 177, 39)
    assert np.all(tp + fn == 239)


@needWavs
@pytest.mark.parametrize("path", [MONO, STEREO], ids=["mono", "stereo"])
def test_detection_rows_are_the_detections(path):
    result = Detector(Parameters()).detectFile(path)
    rows = detectionRows(result.table, result.table["accepted"], result.dates2 is not None, Parameters().tFusion)
    assert np.array_equal(result.table["date"][rows], result.merged[:, 0])
    assert np.array_equal(result.table["channel"][rows], result.merged[:, 1])
