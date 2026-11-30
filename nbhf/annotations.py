"""Hand annotations of a file: one date per click (s, from the start of the file).

Two formats are read:
  - a Raven selection table (tab separated, with the columns "Begin Time (s)" and
    "End Time (s)"). The date of a selection is its centre. Raven writes one row per
    view (Spectrogram 1, Waveform 1) with the same Selection number: a selection is
    counted once.
  - a list of times, one per line, like reference_<Lieu>.txt of
    Caracteristiques_Detecteur.m. Only the first number of a line is read.

Dates are returned sorted, as a float64 array.
"""
import csv
from pathlib import Path

import numpy as np

BEGIN = "Begin Time (s)"
END = "End Time (s)"
SELECTION = "Selection"
REFERENCE_PREFIX = "reference_"


class AnnotationError(ValueError):
    """The file cannot be read as annotations; the message says where."""


def _number(text, path, lineNumber):
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        raise AnnotationError(f"{Path(path).name}, line {lineNumber}: not a number: {text!r}") from None


def readRaven(path):
    """Centres of the selections of a Raven selection table."""
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        rows = [row for row in csv.reader(f, delimiter="\t") if any(cell.strip() for cell in row)]
    if not rows:
        return np.zeros(0)
    header = [cell.strip() for cell in rows[0]]
    for column in (BEGIN, END):
        if column not in header:
            raise AnnotationError(f"{Path(path).name}: no column {column!r}")
    begin, end = header.index(BEGIN), header.index(END)
    selection = header.index(SELECTION) if SELECTION in header else None

    dates = []
    seen = set()
    for k, row in enumerate(rows[1:], start=2):
        if selection is not None:
            key = row[selection].strip() if selection < len(row) else ""
            if key in seen:             # the same selection in another view
                continue
            seen.add(key)
        if max(begin, end) >= len(row):
            raise AnnotationError(f"{Path(path).name}, line {k}: missing columns")
        dates.append((_number(row[begin], path, k) + _number(row[end], path, k)) / 2)
    return np.sort(np.array(dates, dtype=np.float64))


def readTimes(path):
    """The first number of every non-empty line."""
    dates = []
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        for k, line in enumerate(f, start=1):
            fields = line.split()
            if fields:
                dates.append(_number(fields[0], path, k))
    return np.sort(np.array(dates, dtype=np.float64))


def isRaven(path):
    """True if the first non-empty line of the file is the header of a Raven table."""
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            if line.strip():
                return BEGIN in line
    return False


def readAnnotations(path):
    """Sorted dates of the annotations of path, whichever of the two formats it is."""
    return readRaven(path) if isRaven(path) else readTimes(path)


def wavFor(annotationPath):
    """The wav file of the same folder that the annotations describe, None if there
    is none or if the name does not say which one.

    - Raven names its tables after the sound: <stem>.selections.txt,
      <stem>.Table.1.selections.txt… The longest wav stem followed by a dot wins.
    - reference_<Lieu>.txt goes with <Lieu>.wav or <anything>_<Lieu>.wav
      (FichierTest_<Lieu>.wav in Caracteristiques_Detecteur.m).
    """
    annotationPath = Path(annotationPath)
    wavs = [p for p in annotationPath.parent.iterdir()
            if p.is_file() and p.suffix.lower() == ".wav" and not p.name.startswith(".")]
    name = annotationPath.name

    prefixed = [p for p in wavs if name.startswith(p.stem + ".")]
    if prefixed:
        return max(prefixed, key=lambda p: len(p.stem))

    if name.startswith(REFERENCE_PREFIX):
        place = annotationPath.stem[len(REFERENCE_PREFIX):]
        matching = [p for p in wavs if p.stem == place or p.stem.endswith("_" + place)]
        if len(matching) == 1:
            return matching[0]
    return None
