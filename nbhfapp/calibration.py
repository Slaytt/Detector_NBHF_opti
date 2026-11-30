"""Calibration mode, without Qt: annotated files, runs kept for reuse, batches, CSV export.

A batch is one set of parameters (all but coefUmbral and seuil) run on the annotated
files, with the whole grid coefUmbral x seuil computed from one run at the smallest
coefUmbral (see nbhf.calibration). Counts are added over the files before the rates are
computed: averaging the rates would give a file of 10 clicks the weight of a file of 1000.
"""
import csv
import dataclasses
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from nbhf.annotations import readAnnotations, wavFor
from nbhf.calibration import bestCell, gridCounts, scores
from nbhf.parameters import Parameters

GRID_NAMES = ("coefUmbral", "seuil")


def detectionKey(params):
    """What the candidate table depends on: every parameter but the two of the grid and
    tFusion (the merge of the channels is applied to the table afterwards)."""
    return dataclasses.replace(params, coefUmbral=0, seuil=0, tFusion=0)


def changedParameters(params, preset):
    """Names of the parameters (but the two of the grid) that differ from the preset."""
    return [f.name for f in dataclasses.fields(Parameters)
            if f.name not in GRID_NAMES and getattr(params, f.name) != getattr(preset, f.name)]


@dataclass(eq=False)          # compared by identity: it holds arrays
class AnnotatedFile:
    annotationPath: Path
    wavPath: Path = None                # None until found or chosen
    dates: np.ndarray = None            # None if the file could not be read
    error: str = ""

    @classmethod
    def load(cls, path):
        path = Path(path)
        item = cls(path)
        try:
            item.dates = readAnnotations(path)
        except Exception as e:
            item.error = f"{type(e).__name__}: {e}"
        try:
            item.wavPath = wavFor(path)
        except OSError:
            pass
        return item

    @property
    def ready(self):
        return self.dates is not None and self.wavPath is not None


@dataclass
class CachedRun:
    coefRun: float
    table: np.ndarray
    stereo: bool


class RunCache:
    """Candidate tables already computed, by (detectionKey, wav path). A table computed
    at coefRun serves any grid whose smallest coefUmbral is coefRun or more."""

    def __init__(self):
        self._runs = {}

    def get(self, key, wavPath, coefRun):
        run = self._runs.get((key, str(wavPath)))
        return run if run is not None and run.coefRun <= coefRun else None

    def put(self, key, wavPath, run):
        old = self._runs.get((key, str(wavPath)))
        if old is None or run.coefRun <= old.coefRun:
            self._runs[(key, str(wavPath))] = run

    def __len__(self):
        return len(self._runs)


@dataclass(eq=False)
class Batch:
    number: int
    params: Parameters                  # those of the panel when it was computed
    preset: Parameters                  # its preset, to say what was changed
    files: list                         # AnnotatedFile, ready
    coefUmbrals: list
    seuils: list
    tDetect: float
    tp: np.ndarray = None               # shape (len(seuils), len(coefUmbrals))
    fp: np.ndarray = None
    fn: np.ndarray = None
    nAnnotations: int = 0
    precision: np.ndarray = field(default=None, repr=False)
    recall: np.ndarray = field(default=None, repr=False)
    f1: np.ndarray = field(default=None, repr=False)

    def compute(self, runs):
        """runs: one CachedRun per file, in the order of self.files."""
        shape = (len(self.seuils), len(self.coefUmbrals))
        self.tp, self.fp, self.fn = (np.zeros(shape, dtype=np.int64) for _ in range(3))
        for item, run in zip(self.files, runs):
            tp, fp, fn = gridCounts(run.table, run.stereo, item.dates, self.coefUmbrals, self.seuils,
                                    run.coefRun, self.params.tFusion, self.tDetect)
            self.tp += tp
            self.fp += fp
            self.fn += fn
        self.nAnnotations = sum(len(item.dates) for item in self.files)
        self.precision, self.recall, self.f1 = scores(self.tp, self.fp, self.fn)

    def best(self):
        return bestCell(self.f1)

    def runCell(self):
        """(i, j) of the coefUmbral and seuil of self.params, None if not in the grid."""
        i = _index(self.seuils, self.params.seuil)
        j = _index(self.coefUmbrals, self.params.coefUmbral)
        return None if i is None or j is None else (i, j)

    def cellParameters(self, i, j):
        """The parameters of the batch with the coefUmbral and seuil of cell (i, j)."""
        return dataclasses.replace(self.params, coefUmbral=self.coefUmbrals[j], seuil=self.seuils[i])

    def changed(self):
        return changedParameters(self.params, self.preset)


def _index(values, value):
    for k, v in enumerate(values):
        if abs(v - value) < 1e-9:
            return k
    return None


CSV_HEADER = (
    ["batch", "files", "annotations", "tDetect"]
    + [f.name for f in dataclasses.fields(Parameters) if f.name not in GRID_NAMES]
    + ["coefUmbral", "seuil", "tp", "fp", "fn", "precision", "recall", "f1Score"]
)


def _csvNumber(value):
    return "" if isinstance(value, float) and np.isnan(value) else repr(value)


def writePointsCsv(path, batches):
    """One line per cell of every batch. Parameters in the units of the .toml files
    (Hz, s); empty precision / recall / f1Score when undefined."""
    others = [f.name for f in dataclasses.fields(Parameters) if f.name not in GRID_NAMES]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADER)
        for batch in batches:
            fixed = [batch.number, len(batch.files), batch.nAnnotations, batch.tDetect]
            fixed += [getattr(batch.params, name) for name in others]
            for i, seuil in enumerate(batch.seuils):
                for j, coef in enumerate(batch.coefUmbrals):
                    cell = [coef, seuil, int(batch.tp[i, j]), int(batch.fp[i, j]), int(batch.fn[i, j]),
                            float(batch.precision[i, j]), float(batch.recall[i, j]), float(batch.f1[i, j])]
                    writer.writerow([_csvNumber(v) for v in fixed + cell])
