"""nbhfapp: the calibration panel (bottom right of the window) and its model.

Criteria:
  - the key of a run ignores the two thresholds of the grid and tFusion; a table run
    at a coefUmbral serves any grid starting at that value or above;
  - on FitzRoy, the batch gives in the cell of the parameters of A the counts of
    test_calibration (TP 200, FP 177, FN 39), with the wav found from the name;
  - computing again with the same parameters makes a new batch at once, without a run;
  - "Use these parameters" puts the batch and the thresholds of the cell in the
    parameters panel;
  - the CSV has one line per cell of every batch; PNG and SVG images are written;
  - an annotation file that cannot be read is listed as such and not computed;
  - the candidates tab offers the false positives of a run only for an annotated file:
    177 on FitzRoy with the parameters of A, shown in red.

    launch test :
        .venv/bin/python -m pytest tests/test_calibration_app.py
"""
import csv
import dataclasses
import os
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from PySide6.QtCore import QEventLoop, Qt, QTimer                # noqa: E402
from PySide6.QtWidgets import QApplication                       # noqa: E402

from nbhf.parameters import Parameters                           # noqa: E402
from nbhfapp.calibration import (                                # noqa: E402
    CSV_HEADER, CachedRun, RunCache, changedParameters, detectionKey,
)
from nbhfapp.calibration_panel import BEST_OF_BATCHES, BY_COEF, BY_SEUIL   # noqa: E402
from nbhfapp.results_panel import ALL, FALSE_POSITIVES                   # noqa: E402
from nbhfapp.mainwindow import MainWindow                        # noqa: E402

HERE = Path(__file__).resolve().parent
EQ = HERE.parent / "research" / "jeu_equivalence"
STEREO = EQ / "wav" / "FichierTest_FitzRoy.wav"
REFERENCE = EQ / "annotations" / "reference_FitzRoy.txt"


# --- model, no Qt ----------------------------------------------------------------------

def test_detection_key():
    p = Parameters()
    assert detectionKey(p) == detectionKey(dataclasses.replace(p, coefUmbral=6, seuil=0.8, tFusion=0.001))
    assert detectionKey(p) != detectionKey(dataclasses.replace(p, f1clic=110000))
    assert detectionKey(p) != detectionKey(dataclasses.replace(p, chunkDuration=40))


def test_run_cache():
    cache = RunCache()
    key = detectionKey(Parameters())
    cache.put(key, "a.wav", CachedRun(8, None, False))
    assert cache.get(key, "a.wav", 9) is not None and cache.get(key, "a.wav", 8) is not None
    assert cache.get(key, "a.wav", 7) is None
    assert cache.get(detectionKey(Parameters(f1=20000)), "a.wav", 9) is None
    cache.put(key, "a.wav", CachedRun(9, None, False))            # does not replace the more general one
    assert cache.get(key, "a.wav", 8).coefRun == 8
    cache.put(key, "a.wav", CachedRun(6, None, False))
    assert cache.get(key, "a.wav", 6).coefRun == 6 and len(cache) == 1


def test_changed_parameters():
    preset = Parameters()
    assert changedParameters(dataclasses.replace(preset, coefUmbral=6, seuil=0.7), preset) == []
    assert changedParameters(dataclasses.replace(preset, f1clic=110000, tMinimo=0.002), preset) == \
        ["f1clic", "tMinimo"]


# --- the panel in the window --------------------------------------------------------------

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _wait(app, signal, seconds=120):
    loop = QEventLoop()
    got = []
    signal.connect(lambda *args: (got.append(args), loop.quit()))
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()
    assert got, "the signal was not emitted in time"
    app.processEvents()
    return got[0]


@pytest.fixture(scope="module")
def window(app, tmp_path_factory):
    """A window with one batch computed on FitzRoy (grid 8-10 x 0.3-0.5)."""
    if not (STEREO.exists() and REFERENCE.exists()):
        pytest.skip("FitzRoy wav or reference missing")
    folder = tmp_path_factory.mktemp("annotated")
    (folder / STEREO.name).symlink_to(STEREO)                     # the wav next to its reference
    (folder / REFERENCE.name).write_bytes(REFERENCE.read_bytes())
    (folder / "broken.txt").write_text("1.0\nnot a time\n")
    w = MainWindow()
    w.show()
    panel = w.calibrationPanel
    assert panel.addAnnotationFiles([folder / REFERENCE.name, folder / "broken.txt"]) == 2
    assert panel.addAnnotationFiles([folder / REFERENCE.name]) == 0          # already listed
    panel.coefFrom.setValue(8)
    panel.coefTo.setValue(10)
    panel.seuilFrom.setValue(0.3)
    panel.seuilTo.setValue(0.5)
    assert panel.compute() is False                                # a run is needed
    _wait(app, panel.runner.finished)
    w.folder = folder
    yield w
    w.close()


def test_files_are_paired_and_checked(window):
    panel = window.calibrationPanel
    reference, broken = panel.files()
    assert reference.wavPath.name == STEREO.name and len(reference.dates) == 239 and reference.ready
    assert broken.dates is None and "line 2" in broken.error and not broken.ready
    assert panel.filesTable.item(1, 3).toolTip() == broken.error


def test_batch_of_fitzroy(window):
    panel = window.calibrationPanel
    batch = panel.currentBatch()
    assert batch.number == 1 and len(batch.files) == 1 and batch.nAnnotations == 239
    assert batch.coefUmbrals == [8, 9, 10] and batch.seuils == [0.3, 0.4, 0.5]
    i, j = batch.runCell()
    assert (i, j) == (1, 1)
    assert (batch.tp[i, j], batch.fp[i, j], batch.fn[i, j]) == (200, 177, 39)
    assert panel.gridTable.rowCount() == 3 and panel.gridTable.columnCount() == 3
    assert "•" in panel.gridTable.item(i, j).text()
    best = batch.best()
    assert "★" in panel.gridTable.item(*best).text()
    assert panel.currentCell() == best
    assert "Batch 1" in panel.statusLabel.text()


def test_compute_again_reuses_the_run(window, app):
    panel = window.calibrationPanel
    panel.coefFrom.setValue(9)                                     # above the run at 8: no new run
    panel.toleranceSpin.setValue(1.0)
    assert panel.compute() is True
    assert not panel.runner.isRunning()
    batch = panel.currentBatch()
    assert batch.number == 2 and batch.tDetect == pytest.approx(0.001)
    assert batch.coefUmbrals == [9, 10]
    assert [b.number for b in panel.batches()] == [1, 2]


def test_curve_modes(window):
    panel = window.calibrationPanel
    batch = panel.currentBatch()
    panel.modeCombo.setCurrentIndex(BY_COEF)
    assert len(panel.plot.keys()) == batch.tp.size
    panel.modeCombo.setCurrentIndex(BEST_OF_BATCHES)
    assert {key[0] for key in panel.plot.keys()} == {1, 2}
    panel.modeCombo.setCurrentIndex(BY_SEUIL)
    # a click on a point of batch 1 shows batch 1 with that cell selected
    panel._onPointClicked((1, 2, 0))
    assert panel.currentBatch().number == 1 and panel.currentCell() == (2, 0)


def test_use_these_parameters(window, app):
    panel = window.calibrationPanel
    panel._onPointClicked((1, 2, 0))                               # batch 1, ratio 0.5, 8 x std
    panel.useCurrentCell()
    app.processEvents()
    assert window.paramsPanel.current() == Parameters(coefUmbral=8, seuil=0.5)
    window.paramsPanel.setParameters(Parameters())
    assert window.paramsPanel.current() == Parameters()


def test_exports(window, tmp_path):
    panel = window.calibrationPanel
    panel.exportCsv(tmp_path / "points.csv")
    with open(tmp_path / "points.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == CSV_HEADER
    assert len(rows) == 1 + 9 + 6
    line = dict(zip(rows[0], rows[1 + 3 + 1]))                     # batch 1, seuil 0.4, 9 x std
    assert (line["batch"], line["seuil"], line["coefUmbral"]) == ("1", "0.4", "9.0")
    assert (line["tp"], line["fp"], line["fn"]) == ("200", "177", "39")
    assert float(line["precision"]) == pytest.approx(200 / 377)
    assert line["f1clic"] == "120000" and line["tDetect"] == "0.0015"

    for name in ("curve.png", "curve.svg"):
        panel.exportImage(tmp_path / name)
        assert (tmp_path / name).stat().st_size > 1000
    assert (tmp_path / "curve.svg").read_text(encoding="utf-8").lstrip().startswith("<?xml")


def test_false_positives_in_the_candidates_tab(window, app, tmp_path):
    w = window
    mono = EQ / "wav" / "6209.260514052458.wav"
    w.filesPanel.addPaths([STEREO] + ([mono] if mono.exists() else []))
    w.filesPanel.outputEdit.setText(str(tmp_path))
    w.startRun()
    _wait(app, w.runner.finished)
    results = w.resultsPanel
    fpItem = results.filterCombo.model().item(FALSE_POSITIVES)

    w.filesPanel.selectPath(STEREO)
    app.processEvents()
    assert fpItem.isEnabled()
    results.filterCombo.setCurrentIndex(FALSE_POSITIVES)
    assert results.proxy.rowCount() == 177
    assert "177" in results.titleLabel.text()
    rows = [results.proxy.mapToSource(results.proxy.index(r, 0)).row() for r in range(results.proxy.rowCount())]
    assert all(results.model.accepted(r) for r in rows)
    color = results.model.data(results.model.index(rows[0], 0), Qt.ItemDataRole.ForegroundRole).color()
    assert color.red() > 150 and color.green() < 100

    w.calibrationPanel.toleranceSpin.setValue(0.5)                 # stricter: more false positives
    app.processEvents()
    assert results.proxy.rowCount() > 177
    w.calibrationPanel.toleranceSpin.setValue(1.5)
    app.processEvents()
    assert results.proxy.rowCount() == 177

    # the Raven table of these false positives
    assert results.exportFalsePositivesButton.isEnabled()
    target = tmp_path / "fp.selections.txt"
    assert w.exportFalsePositives(target) == 177
    lines = target.read_text(encoding="utf-8").splitlines()
    header = lines[0].split("\t")
    assert header[3:5] == ["Begin Time (s)", "End Time (s)"] and header[-1] == "Nearest annotation (ms)"
    assert len(lines) == 1 + 177
    from nbhf.annotations import readRaven
    centres = readRaven(target)                                    # read back as Raven
    fpDates = np.sort(w.runs[str(STEREO)].table["date"][results.model._falsePositive])
    assert np.allclose(centres, fpDates, atol=1e-9)
    gaps = np.array([float(line.split("\t")[-1]) for line in lines[1:]])
    # within the tolerance of an annotation already paired: the 12 doublets (212 - 200)
    assert int(np.sum(np.abs(gaps) < 1.5)) == 12

    if mono.exists():                                              # no annotations: no filter
        w.filesPanel.selectPath(mono)
        app.processEvents()
        assert not fpItem.isEnabled() and results.filterCombo.currentIndex() == ALL
        assert not results.exportFalsePositivesButton.isEnabled()
        assert w.exportFalsePositives(tmp_path / "none.txt") is None
