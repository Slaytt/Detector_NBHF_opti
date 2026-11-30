"""Export of the results of the last run, with the parameters of that run. No Qt.

The decision is the one the run took (the `accepted` column of the candidate tables);
nothing is recomputed, the audio is not read again.
"""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nbhf.output import (
    bilanHeader, bilanLine, writeChannel, writeMerged,
)
from nbhf.raven import (
    RAVEN_HEADER, TRAIN_HEADER, clickSelections, trainSelections, writeSelections,
)
from nbhf.fusion import mergeChannels

CLICKS, TRAINS = "clicks", "trains"


@dataclass
class ExportOptions:
    res: bool = False               # Res_*.txt and BilanTot.txt
    raven: bool = True              # Raven selection tables
    ravenMode: str = CLICKS         # CLICKS or TRAINS
    maxGap: float = 0.5             # s, largest gap inside a train


@dataclass
class FileRun:
    """What the interface keeps about a processed file."""
    path: Path
    table: object                   # candidate table
    sampleRate: int
    stereo: bool
    nMerged: int                    # detections after merging the channels


def ravenName(wavName):
    return f"{Path(wavName).stem}.nbhf.selections.txt"


def falsePositivesName(wavName):
    return f"{Path(wavName).stem}.nbhf.fp.selections.txt"


FALSE_POSITIVES_HEADER = RAVEN_HEADER + ("Nearest annotation (ms)",)


def writeFalsePositives(path, run, falsePositive, params, annotations):
    """Raven selection table of the false positives of run (falsePositive: one boolean
    per candidate), one click per line like the export, plus the signed gap to the
    nearest annotation (detection - annotation, ms): an echo shows as a few ms after
    an annotated click. Returns the number of selections written."""
    rows = clickSelections(run.table, falsePositive, run.sampleRate, params.f1clic, params.f2clic)
    dates = np.sort(run.table["date"][falsePositive], kind="stable")      # the order of rows
    annotations = np.sort(np.asarray(annotations, dtype=np.float64))
    lines = []
    for row, date in zip(rows, dates.tolist()):
        gap = ""
        if len(annotations):
            k = int(np.searchsorted(annotations, date))
            near = [annotations[i] for i in (k - 1, k) if 0 <= i < len(annotations)]
            nearest = min(near, key=lambda a: abs(date - a))
            gap = f"{(date - nearest) * 1000:.3f}"
        lines.append(row + (gap,))
    writeSelections(path, lines, FALSE_POSITIVES_HEADER)
    return len(lines)


def exportRuns(runs, outDir, params, options, bilanHeaderText=None):
    """Write the chosen files for every run. params are those of the run.
    bilanHeaderText: header of BilanTot.txt, in the language of the interface;
    None gives the header of A. Returns the list of files written."""
    outDir = Path(outDir)
    outDir.mkdir(parents=True, exist_ok=True)
    written = []
    bilanLines = []

    for run in runs:
        stem = Path(run.path).stem
        mask = run.table["accepted"]

        if options.res:
            dates1 = run.table["date"][mask & (run.table["channel"] == 1)]
            dates2 = run.table["date"][mask & (run.table["channel"] == 2)] if run.stereo else None
            merged = mergeChannels(dates1, dates2, params.tFusion)
            if dates2 is not None:
                for channel, dates in ((1, dates1), (2, dates2)):
                    target = outDir / f"Res_{stem}_Canal{channel}.txt"
                    writeChannel(target, dates)
                    written.append(target)
            target = outDir / f"Res_{stem}.txt"
            writeMerged(target, merged)
            written.append(target)
            n2 = 0 if dates2 is None else len(dates2)
            bilanLines.append(bilanLine(Path(run.path).name, len(dates1), n2, len(merged)))

        if options.raven:
            target = outDir / ravenName(run.path)
            if options.ravenMode == TRAINS:
                rows = trainSelections(run.table, mask, run.sampleRate, params.f1clic, params.f2clic,
                                       maxGap=options.maxGap)
                writeSelections(target, rows, TRAIN_HEADER)
            else:
                rows = clickSelections(run.table, mask, run.sampleRate, params.f1clic, params.f2clic)
                writeSelections(target, rows, RAVEN_HEADER)
            written.append(target)

    if options.res:
        # lines as A; no "Duree totale": an export computes nothing
        if bilanHeaderText is None:
            bilanHeaderText = bilanHeader(params.seuil, params.coefUmbral, params.fcutLow, params.fcutHigh,
                                          params.f1clic, params.f2clic, params.f1, params.f2)
        target = outDir / "BilanTot.txt"
        with open(target, "w", encoding="utf-8") as bilan:
            bilan.write(bilanHeaderText)
            bilan.writelines(bilanLines)
        written.append(target)

    return written
