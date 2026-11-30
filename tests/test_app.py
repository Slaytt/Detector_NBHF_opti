"""nbhfapp: the window, driven without a screen.

These tests click nothing with a mouse: they call what the buttons call and read what
the widgets show. The computation runs in the real separate process. They do not check
how the window looks.

Criteria:
  - an untouched parameter panel gives exactly Parameters() (the values of A*);
  - after a run, the counters and decisions shown are those of the run and the Res files
    those of A;
  - changing a parameter flags the results as outdated;
  - the Delete key (Backspace on a Mac) removes the selected files, not while a run goes on;
  - wav files and folders dropped on the window are added, other drops are refused;
  - the Spanish translation loads and covers every text;
  - the exported BilanTot.txt is in the language of the interface, its lines are A's.

    launch test :
        .venv/bin/python -m pytest tests/test_app.py
"""

import os
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEventLoop, Qt, QTimer, QTranslator  # noqa: E402
from PySide6.QtTest import QTest                                # noqa: E402
from PySide6.QtWidgets import QApplication                      # noqa: E402

from nbhf.parameters import Parameters                          # noqa: E402
from nbhfapp.export import CLICKS, ExportOptions, ravenName     # noqa: E402
from nbhfapp.export_dialog import bilanHeaderText               # noqa: E402
from nbhfapp.files_panel import FilesPanel                      # noqa: E402
from nbhfapp.mainwindow import MainWindow                       # noqa: E402
from nbhfapp.params_panel import ParamsPanel                    # noqa: E402

HERE = Path(__file__).resolve().parent
WAV_DIR = HERE.parent / "research" / "jeu_equivalence" / "wav"
RES_DIR = HERE.parent / "research" / "jeu_equivalence" / "references_A_v2"
I18N_DIR = HERE.parent / "nbhfapp" / "i18n"

MONO = "6209.260514052458.wav"
STEREO = "FichierTest_FitzRoy.wav"
HAVE_WAVS = all((WAV_DIR / f).exists() for f in (MONO, STEREO))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _wait(app, signal, seconds=120):
    """Run the event loop until signal is emitted."""
    loop = QEventLoop()
    got = []
    signal.connect(lambda *args: (got.append(args), loop.quit()))
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()
    assert got, "the signal was not emitted in time"
    return got[0]


@pytest.fixture(scope="module")
def window(app, tmp_path_factory):
    """A window on which one run of two files has finished."""
    if not HAVE_WAVS:
        pytest.skip("missing wav files in research/jeu_equivalence/wav")
    out = tmp_path_factory.mktemp("run")
    w = MainWindow()
    w.show()
    w.filesPanel.addPaths([WAV_DIR / MONO, WAV_DIR / STEREO])
    w.filesPanel.outputEdit.setText(str(out))
    w.startRun()
    _wait(app, w.runner.finished)
    app.processEvents()
    w.outDir = out
    yield w
    w.close()


def test_untouched_panel_is_A_star(app):
    panel = ParamsPanel()
    assert panel.current() == Parameters()
    assert panel.modifiedLabel.text() == ""
    for name in ("coefUmbral", "fcutLow", "fcutHigh", "f1clic", "f2clic", "f1", "f2"):
        assert type(getattr(panel.current(), name)) is type(getattr(Parameters(), name)), name


def test_edited_panel(app):
    panel = ParamsPanel()
    panel.setValue("f1clic", 110000)
    panel.setValue("seuil", 0.6)
    p = panel.current()
    assert p.f1clic == 110000 and type(p.f1clic) is int          # the core does f1clic // 1000
    assert p.seuil == 0.6
    assert panel.modifiedLabel.text() != ""
    assert p == Parameters(f1clic=110000, seuil=0.6)
    panel.setValue("f1clic", 120000)
    panel.setValue("seuil", 0.4)
    assert panel.current() == Parameters() and panel.modifiedLabel.text() == ""


def test_run_shows_the_results_of_A(window):
    w = window
    assert set(Path(p).name for p in w.runs) == {MONO, STEREO}
    for name in (f"Res_{Path(MONO).stem}.txt", f"Res_{Path(STEREO).stem}.txt"):
        assert (w.outDir / name).read_bytes() == (RES_DIR / name).read_bytes()

    w.filesPanel.selectPath(WAV_DIR / STEREO)
    run = w.runs[str(WAV_DIR / STEREO)]
    assert STEREO in w.resultsPanel.titleLabel.text()
    assert w.resultsPanel.proxy.rowCount() == len(run.table)
    decisions = [w.resultsPanel.model.accepted(r) for r in range(len(run.table))]
    assert np.array_equal(decisions, run.table["accepted"])
    w.resultsPanel.filterCombo.setCurrentIndex(1)
    assert w.resultsPanel.proxy.rowCount() == int(run.table["accepted"].sum())
    w.resultsPanel.filterCombo.setCurrentIndex(0)
    assert w.exportAction.isEnabled()
    assert not w.summaryPanel.staleLabel.isVisible()


def test_summary_gives_the_counts_of_A(window):
    w = window
    rows = {name: (c, a, d) for name, c, a, d in w.summaryPanel.rows()}
    for name in (MONO, STEREO):
        table = w.runs[str(WAV_DIR / name)].table
        merged = (RES_DIR / f"Res_{Path(name).stem}.txt").read_text().splitlines()
        assert rows[name] == (len(table), int(table["accepted"].sum()), len(merged)), name
    assert rows["Total"] == tuple(rows[MONO][k] + rows[STEREO][k] for k in range(3))


def test_changed_parameter_flags_the_results(window, app):
    w = window
    w.filesPanel.selectPath(WAV_DIR / MONO)
    w.paramsPanel.setValue("coefUmbral", 12)
    app.processEvents()
    assert w.summaryPanel.staleLabel.isVisible()
    w.paramsPanel.setValue("coefUmbral", 9)
    app.processEvents()
    assert not w.summaryPanel.staleLabel.isVisible()
    assert w.paramsPanel.current() == Parameters()
    w.paramsPanel.setValue("seuil", 0.6)                          # seuil too needs a new run now
    app.processEvents()
    assert w.summaryPanel.staleLabel.isVisible()
    w.paramsPanel.setValue("seuil", 0.4)
    app.processEvents()
    assert not w.summaryPanel.staleLabel.isVisible()


def test_export_from_the_window(window, tmp_path):
    w = window
    written = w.export(str(tmp_path / "exp"), ExportOptions(res=True, raven=True, ravenMode=CLICKS))
    names = {p.name for p in written}
    assert {ravenName(MONO), ravenName(STEREO), "BilanTot.txt"} <= names
    name = f"Res_{Path(STEREO).stem}.txt"
    assert (tmp_path / "exp" / name).read_bytes() == (RES_DIR / name).read_bytes()
    # no translator installed: English header, then the lines of A
    bilan = (tmp_path / "exp" / "BilanTot.txt").read_text(encoding="utf-8").splitlines()
    assert bilan[0].startswith("Level ratio threshold: 0.400000, amplitude threshold (× std) 9,")
    assert len(bilan) == 5 + len(w.runs)
    assert bilan[4].split(" \t ") == ["File", "channel 1", "channel 2", "total "]
    assert {line.split(" \t ")[0] for line in bilan[5:]} == {MONO, STEREO}


def test_bad_parameters_are_refused(app):
    w = MainWindow()
    assert w.parameterProblems(Parameters()) == []
    assert len(w.parameterProblems(Parameters(f1clic=140000, f2clic=120000, f1=90000, f2=30000))) == 2
    w.close()


def test_spanish_translation_is_complete(app):
    import xml.etree.ElementTree as ET
    ts = I18N_DIR / "nbhfapp_es.ts"
    qm = I18N_DIR / "nbhfapp_es.qm"
    assert ts.exists() and qm.exists()
    for message in ET.parse(ts).getroot().iter("message"):
        translation = message.find("translation")
        assert translation.text and translation.get("type") != "unfinished", message.find("source").text

    translator = QTranslator()
    assert translator.load(str(qm))
    app.installTranslator(translator)
    try:
        w = MainWindow()
        assert w.filesPanel.runButton.text() == "Calcular"
        assert w.exportAction.text() == "Exportar…"
        w.close()
        header = bilanHeaderText(Parameters()).splitlines()
        assert len(header) == 5
        assert header[0].startswith("Umbral del cociente de niveles: 0.400000,")
        assert header[1] == "Banda del clic 120000 - 140000 Hz, banda de referencia 30000 - 90000 Hz  "
        assert header[3] == " Detecciones: "
        assert header[4] == "Archivo \t canal 1 \t canal 2 \t total "
    finally:
        app.removeTranslator(translator)


def test_delete_key_removes_the_selected_files(app, tmp_path):
    panel = FilesPanel()
    # the files need not exist: an unreadable file is listed, in error
    paths = [tmp_path / f"{name}.wav" for name in ("a", "b", "c", "d")]
    panel.addPaths(paths)
    changes = []
    panel.listChanged.connect(lambda: changes.append(1))

    panel.table.selectRow(1)
    QTest.keyClick(panel.table, Qt.Key.Key_Delete)
    assert panel.paths() == [paths[0], paths[2], paths[3]]

    panel.table.selectRow(0)                                      # the "delete" key of a Mac
    QTest.keyClick(panel.table, Qt.Key.Key_Backspace)
    assert panel.paths() == [paths[2], paths[3]]
    assert len(changes) == 2

    panel.setRunning(True)                                        # no removal during a run
    panel.table.selectRow(0)
    QTest.keyClick(panel.table, Qt.Key.Key_Delete)
    assert panel.paths() == [paths[2], paths[3]]

    panel.setRunning(False)                                       # the key stays a key in the field
    panel.outputEdit.setText("abc")
    QTest.keyClick(panel.outputEdit, Qt.Key.Key_Backspace)
    assert panel.outputEdit.text() == "ab"
    assert panel.paths() == [paths[2], paths[3]]
    panel.close()


def _drop(app, widget, paths):
    """Drag paths from the Finder onto widget and drop them. Returns True if the
    drag was accepted."""
    from PySide6.QtCore import QMimeData, QPoint, QPointF, QUrl
    from PySide6.QtGui import QDragEnterEvent, QDropEvent

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    mime.setText("\n".join(str(path) for path in paths))         # the Finder gives the text too
    actions = Qt.DropAction.CopyAction | Qt.DropAction.MoveAction
    enter = QDragEnterEvent(QPoint(5, 5), actions, mime, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
    app.sendEvent(widget, enter)
    if not enter.isAccepted():
        return False
    drop = QDropEvent(QPointF(5, 5), actions, mime, Qt.MouseButton.LeftButton,
                      Qt.KeyboardModifier.NoModifier)
    app.sendEvent(widget, drop)
    assert drop.dropAction() == Qt.DropAction.CopyAction          # never a move in the Finder
    return True


def test_drop_from_the_finder(app, tmp_path):
    w = MainWindow()
    files = [tmp_path / name for name in ("a.wav", "b.WAV", "notes.txt")]
    folder = tmp_path / "folder"
    folder.mkdir()
    inside = [folder / "c.wav", folder / "d.wav", folder / ".hidden.wav"]
    for path in files + inside:
        path.write_bytes(b"")                                      # unreadable: listed, in error

    assert _drop(app, w, [files[2]]) is False                     # nothing to add: refused
    assert w.filesPanel.paths() == []

    assert _drop(app, w, files)                                    # the txt is ignored
    assert w.filesPanel.paths() == files[:2]
    assert _drop(app, w, [folder, files[0]])                       # a folder, and a file already there
    assert w.filesPanel.paths() == files[:2] + inside[:2]

    # on a text field the drop is for the list, and the field keeps its text
    field = w.filesPanel.outputEdit
    before = field.text()
    (tmp_path / "e.wav").write_bytes(b"")
    assert _drop(app, field, [tmp_path / "e.wav"])
    assert w.filesPanel.paths()[-1] == tmp_path / "e.wav"
    assert field.text() == before

    w.filesPanel.setRunning(True)                                  # no drop during a run
    (tmp_path / "f.wav").write_bytes(b"")
    assert _drop(app, w, [tmp_path / "f.wav"]) is False
    w.filesPanel.setRunning(False)
    w.close()
