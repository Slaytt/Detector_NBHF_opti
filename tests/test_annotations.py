"""nbhf.annotations: hand annotations read as sorted dates, and the wav they describe.

Criteria:
  - reference_FitzRoy.txt (one time per line) gives its 239 times;
  - a Raven table gives the centres of its selections, each selection once even when
    Raven wrote it for several views;
  - the format is recognised from the file itself;
  - a line that is not a number is reported with its line number;
  - the wav of the same folder is found from the name of the annotations.

    launch test :
        .venv/bin/python -m pytest tests/test_annotations.py
"""
from pathlib import Path

import numpy as np
import pytest

from nbhf.annotations import (
    AnnotationError, isRaven, readAnnotations, readRaven, readTimes, wavFor,
)

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent / "research" / "jeu_equivalence" / "annotations" / "reference_FitzRoy.txt"

RAVEN = (
    "Selection\tView\tChannel\tBegin Time (s)\tEnd Time (s)\tLow Freq (Hz)\tHigh Freq (Hz)\n"
    "1\tSpectrogram 1\t1\t2.0000\t2.0010\t120000\t140000\n"
    "1\tWaveform 1\t1\t2.0000\t2.0010\t120000\t140000\n"
    "3\tSpectrogram 1\t1\t0.5000\t0.5020\t120000\t140000\n"
    "2\tSpectrogram 1\t2\t1.0000\t1.0004\t120000\t140000\n"
    "2\tWaveform 1\t2\t1.0000\t1.0004\t120000\t140000\n"
)


def _write(path, text, encoding="utf-8"):
    path.write_text(text, encoding=encoding)
    return path


@pytest.mark.skipif(not REFERENCE.exists(), reason="reference_FitzRoy.txt missing")
def test_reference_fitzroy():
    dates = readAnnotations(REFERENCE)
    assert len(dates) == 239
    assert dates[0] == 2.338733 and dates[-1] == 213.755535
    assert np.all(np.diff(dates) > 0)
    assert not isRaven(REFERENCE)


def test_times_file(tmp_path):
    path = _write(tmp_path / "t.txt", "\n3.5\r\n  1,25 \t comment\n\n2\n")
    assert readTimes(path).tolist() == [1.25, 2.0, 3.5]          # sorted, decimal comma, first column
    assert readTimes(_write(tmp_path / "empty.txt", "")).tolist() == []


def test_times_file_with_a_bad_line(tmp_path):
    path = _write(tmp_path / "t.txt", "1.0\n2.0\nabc\n")
    with pytest.raises(AnnotationError, match="line 3"):
        readTimes(path)


def test_raven_centres_each_selection_once(tmp_path):
    path = _write(tmp_path / "x.selections.txt", RAVEN)
    assert isRaven(path)
    dates = readRaven(path)
    assert np.allclose(dates, [0.501, 1.0002, 2.0005])
    assert np.array_equal(readAnnotations(path), dates)


def test_raven_written_with_a_bom_and_without_selection_column(tmp_path):
    text = "Begin Time (s)\tEnd Time (s)\n1.0\t1.002\n0.2\t0.2\n"
    path = _write(tmp_path / "x.txt", text, encoding="utf-8-sig")
    assert isRaven(path)
    assert np.allclose(readAnnotations(path), [0.2, 1.001])


def test_raven_without_end_time(tmp_path):
    path = _write(tmp_path / "x.txt", "Selection\tBegin Time (s)\n1\t2.0\n")
    with pytest.raises(AnnotationError, match="End Time"):
        readRaven(path)


def test_wav_found_from_the_name(tmp_path):
    for name in ("6209.2605.wav", "6209.260514082959.wav", "FichierTest_FitzRoy.wav", "Other_FitzRoyBis.wav"):
        (tmp_path / name).write_bytes(b"")
    assert wavFor(tmp_path / "6209.260514082959.selections.txt").name == "6209.260514082959.wav"
    assert wavFor(tmp_path / "6209.260514082959.Table.1.selections.txt").name == "6209.260514082959.wav"
    assert wavFor(tmp_path / "6209.2605.selections.txt").name == "6209.2605.wav"
    assert wavFor(tmp_path / "reference_FitzRoy.txt").name == "FichierTest_FitzRoy.wav"
    assert wavFor(tmp_path / "reference_Bahia.txt") is None
    assert wavFor(tmp_path / "notes.txt") is None

    (tmp_path / "Copy_FitzRoy.wav").write_bytes(b"")              # two candidates: no guess
    assert wavFor(tmp_path / "reference_FitzRoy.txt") is None
