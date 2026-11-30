"""Zone 5 (bottom right): calibration of the detector against hand annotations.

Annotated files (a Raven table or a list of times, each with its wav), a tolerance and
two grids (amplitude threshold, level ratio threshold). Compute runs the detector once
per file at the smallest amplitude threshold of the grid, in the separate process, and
computes every cell from these candidates (nbhf.calibration). Each Compute makes a
batch; the batches are compared on the curve, where a click on a point shows its batch. A run already done
with the same parameters is not done again.

The panel does not know the parameters panel: the window gives it a function that
returns the parameters shown, and receives the parameters chosen in the grid
(useParameters).
"""
import dataclasses
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
    QTabWidget, QVBoxLayout, QWidget,
)

from nbhf.calibration import gridValues, paretoFront
from nbhf.reading import read_info
from nbhfapp.calibration import (
    AnnotatedFile, Batch, CachedRun, RunCache, detectionKey, writePointsCsv,
)
from nbhfapp.calibration_plot import PrecisionRecallPlot, batchColor, orderedColors
from nbhfapp.worker import Runner

COL_ANNOTATIONS, COL_AUDIO, COL_CLICKS, COL_STATE = range(4)
BY_SEUIL, BY_COEF, BEST_OF_BATCHES = range(3)
TAB_FILES, TAB_GRID, TAB_CURVE = range(3)

DEFAULT_TDETECT = 0.0015            # s, t_detect of Caracteristiques_Detecteur.m
MAX_CELLS = 2500
F1_LOW, F1_HIGH = (245, 245, 245), (99, 190, 123)       # cell colour for F1 = 0 and F1 = 1


def rate(value):
    return "–" if value != value else f"{value:.2f}"


def f1Color(f1):
    t = 0.0 if f1 != f1 else min(max(f1, 0.0), 1.0)
    return QColor(*(round(a + (b - a) * t) for a, b in zip(F1_LOW, F1_HIGH)))


class CalibrationPanel(QWidget):
    useParameters = Signal(object)          # Parameters of the cell chosen
    annotationsChanged = Signal()           # files, their wav or the tolerance changed

    def __init__(self, paramsProvider, defaults, parent=None):
        """paramsProvider(): (parameters shown, their preset), or None if they cannot be
        used (the provider says why). defaults: Parameters around which the grids start."""
        super().__init__(parent)
        self._paramsProvider = paramsProvider
        self._files = []                    # row k of filesTable <-> self._files[k]
        self._cache = RunCache()
        self._batches = []
        self._current = None                # the batch shown in the grid and the curve
        self._pending = None                # (batch, detectionKey) while its runs go on
        self._stopping = False
        self._nextNumber = 1
        self.runner = Runner(self)

        title = QLabel(self.tr("Calibration"))
        bold = QFont(title.font())
        bold.setBold(True)
        title.setFont(bold)
        self.computeButton = QPushButton(self.tr("Compute metrics"))
        self.computeButton.setToolTip(self.tr(
            "Runs the detector on the annotated files with the parameters of the panel, "
            "and computes the grid of the two thresholds"))
        self.stopButton = QPushButton(self.tr("Stop"))
        self.statusLabel = QLabel()
        self.statusLabel.setWordWrap(True)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._filesTab(), self.tr("Annotated files"))
        self.tabs.addTab(self._gridTab(), self.tr("Grid"))
        self.tabs.addTab(self._curveTab(), self.tr("Curve"))

        top = QHBoxLayout()
        top.addWidget(title)
        top.addWidget(self.statusLabel, 1)
        top.addWidget(self.computeButton)
        top.addWidget(self.stopButton)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.tabs, 1)

        self.computeButton.clicked.connect(self.compute)
        self.toleranceSpin.valueChanged.connect(self.annotationsChanged)
        self.stopButton.clicked.connect(self.stop)
        self.runner.fileStarted.connect(self._onStarted)
        self.runner.fileDone.connect(self._onDone)
        self.runner.fileFailed.connect(self._onFailed)
        self.runner.finished.connect(self._onFinished)
        self.runner.crashed.connect(self._onCrashed)

        self.setGridDefaults(defaults)
        self._refresh()

    # --- the three tabs ----------------------------------------------------------------

    def _filesTab(self):
        self.addButton = QPushButton(self.tr("Add annotations…"))
        self.addButton.setToolTip(self.tr(
            "Raven selection tables, or text files with one time (s) per line. "
            "The audio file of the same folder is found by its name."))
        self.audioButton = QPushButton(self.tr("Choose audio file…"))
        self.removeButton = QPushButton(self.tr("Remove"))

        self.filesTable = QTableWidget(0, 4)
        self.filesTable.setHorizontalHeaderLabels([
            self.tr("Annotations"), self.tr("Audio file"), self.tr("Clicks"), self.tr("Status")])
        self.filesTable.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.filesTable.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.filesTable.verticalHeader().setVisible(False)
        self.filesTable.verticalHeader().setDefaultSectionSize(22)
        header = self.filesTable.horizontalHeader()
        header.setSectionResizeMode(COL_ANNOTATIONS, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_AUDIO, QHeaderView.ResizeMode.Stretch)
        for column in (COL_CLICKS, COL_STATE):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)

        def spin(decimals, low, high, step, suffix=""):
            box = QDoubleSpinBox()
            box.setDecimals(decimals)
            box.setRange(low, high)
            box.setSingleStep(step)
            box.setSuffix(suffix)
            box.setAlignment(Qt.AlignmentFlag.AlignRight)
            return box

        self.toleranceSpin = spin(2, 0.01, 100, 0.1, " ms")
        self.toleranceSpin.setValue(DEFAULT_TDETECT * 1000)
        self.toleranceSpin.setToolTip(self.tr(
            "A detection and an annotation closer than this make a pair"))
        self.coefFrom, self.coefTo, self.coefStep = (spin(1, 0.1, 1000, 0.5) for _ in range(3))
        self.seuilFrom, self.seuilTo, self.seuilStep = (spin(2, 0, 10, 0.05) for _ in range(3))
        self.coefStep.setMinimum(0.1)
        self.seuilStep.setMinimum(0.01)

        settings = QGridLayout()
        settings.addWidget(QLabel(self.tr("Tolerance")), 0, 0)
        settings.addWidget(self.toleranceSpin, 0, 1)
        for column, text in enumerate((self.tr("From"), self.tr("To"), self.tr("Step")), start=1):
            label = QLabel(text)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            settings.addWidget(label, 1, column)
        settings.addWidget(QLabel(self.tr("Amplitude threshold (× std)")), 2, 0)
        settings.addWidget(QLabel(self.tr("Level ratio threshold")), 3, 0)
        for column, (a, b) in enumerate(zip((self.coefFrom, self.coefTo, self.coefStep),
                                            (self.seuilFrom, self.seuilTo, self.seuilStep)), start=1):
            settings.addWidget(a, 2, column)
            settings.addWidget(b, 3, column)
        settings.setRowStretch(4, 1)

        buttons = QHBoxLayout()
        buttons.addWidget(self.addButton)
        buttons.addWidget(self.audioButton)
        buttons.addWidget(self.removeButton)
        buttons.addStretch()

        left = QVBoxLayout()
        left.addLayout(buttons)
        left.addWidget(self.filesTable, 1)

        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.addLayout(left, 3)
        layout.addLayout(settings, 2)

        self.addButton.clicked.connect(self._chooseAnnotations)
        self.audioButton.clicked.connect(self._chooseAudio)
        self.removeButton.clicked.connect(self.removeSelected)
        self.filesTable.itemSelectionChanged.connect(self._refresh)
        return tab

    def _gridTab(self):
        self.gridLegend = QLabel(self.tr(
            "Rows: level ratio threshold. Columns: amplitude threshold (× std). "
            "★ best F1, • parameters of the panel when the batch was computed."))
        self.gridLegend.setWordWrap(True)
        self.gridTable = QTableWidget(0, 0)
        self.gridTable.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.gridTable.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.detailLabel = QLabel()
        self.detailLabel.setWordWrap(True)
        self.useButton = QPushButton(self.tr("Use these parameters"))
        self.useButton.setToolTip(self.tr(
            "Puts the parameters of this batch, with these two thresholds, in the parameters panel"))

        bottom = QHBoxLayout()
        bottom.addWidget(self.detailLabel, 1)
        bottom.addWidget(self.useButton)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(self.gridLegend)
        layout.addWidget(self.gridTable, 1)
        layout.addLayout(bottom)

        self.gridTable.currentCellChanged.connect(self._onCellChanged)
        self.useButton.clicked.connect(self.useCurrentCell)
        return tab

    def _curveTab(self):
        self.modeCombo = QComboBox()
        self.modeCombo.addItems([
            self.tr("One curve per level ratio threshold"),
            self.tr("One curve per amplitude threshold"),
            self.tr("Best points of each batch"),
        ])
        self.exportImageButton = QPushButton(self.tr("Export image…"))
        self.exportCsvButton = QPushButton(self.tr("Export CSV…"))
        self.exportCsvButton.setToolTip(self.tr("Every cell of every batch, with its parameters"))
        self.plot = PrecisionRecallPlot()
        self.plot.setLabels(self.tr("Recall"), self.tr("Precision"))

        top = QHBoxLayout()
        top.addWidget(self.modeCombo)
        top.addStretch()
        top.addWidget(self.exportImageButton)
        top.addWidget(self.exportCsvButton)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addLayout(top)
        layout.addWidget(self.plot, 1)

        self.modeCombo.currentIndexChanged.connect(self._drawCurve)
        self.exportImageButton.clicked.connect(self._chooseImage)
        self.exportCsvButton.clicked.connect(self._chooseCsv)
        self.plot.pointClicked.connect(self._onPointClicked)
        return tab

    # --- annotated files ----------------------------------------------------------------

    def setGridDefaults(self, params):
        """Grids around the thresholds of params: they contain them."""
        c, s = params.coefUmbral, params.seuil
        self.coefFrom.setValue(max(1, c - 3))
        self.coefTo.setValue(c + 3)
        self.coefStep.setValue(1)
        self.seuilFrom.setValue(max(0.0, round(s - 0.2, 2)))
        self.seuilTo.setValue(round(s + 0.5, 2))
        self.seuilStep.setValue(0.1)

    def files(self):
        return list(self._files)

    def tolerance(self):
        """tDetect (s) as set."""
        return self.toleranceSpin.value() / 1000

    def annotationsFor(self, wavPath):
        """Dates of the annotations of wavPath (the first readable file listed for it),
        None if there are none."""
        target = Path(wavPath).resolve()
        for item in self._files:
            if item.dates is not None and item.wavPath is not None and item.wavPath.resolve() == target:
                return item.dates
        return None

    def batches(self):
        return list(self._batches)

    def currentBatch(self):
        return self._current

    def addAnnotationFiles(self, paths):
        """Add annotation files, skipping those already listed. Returns the number added."""
        listed = {f.annotationPath for f in self._files}
        added = 0
        for path in map(Path, paths):
            if path in listed:
                continue
            listed.add(path)
            self._files.append(AnnotatedFile.load(path))
            row = self.filesTable.rowCount()
            self.filesTable.insertRow(row)
            for column in range(4):
                item = QTableWidgetItem("")
                if column == COL_CLICKS:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.filesTable.setItem(row, column, item)
            self._fillFileRow(row)
            added += 1
        self._refresh()
        if added:
            self.annotationsChanged.emit()
        return added

    def setAudio(self, row, path):
        self._files[row].wavPath = Path(path)
        self._fillFileRow(row)
        self._refresh()
        self.annotationsChanged.emit()

    def removeSelected(self):
        if self.runner.isRunning():
            return
        rows = sorted(self._selectedFileRows(), reverse=True)
        for row in rows:
            self.filesTable.removeRow(row)
            del self._files[row]
        self._refresh()
        if rows:
            self.annotationsChanged.emit()

    def _fillFileRow(self, row):
        item = self._files[row]
        name = self.filesTable.item(row, COL_ANNOTATIONS)
        name.setText(item.annotationPath.name)
        name.setToolTip(str(item.annotationPath))
        audio = self.filesTable.item(row, COL_AUDIO)
        audio.setText(item.wavPath.name if item.wavPath else "—")
        audio.setToolTip(str(item.wavPath) if item.wavPath else
                         self.tr("Not found in the folder of the annotations: choose it"))
        self.filesTable.item(row, COL_CLICKS).setText("" if item.dates is None else str(len(item.dates)))
        if item.dates is None:
            self._setFileState(row, self.tr("Unreadable"), item.error)
        elif item.wavPath is None:
            self._setFileState(row, self.tr("No audio file"))
        else:
            self._setFileState(row, self.tr("Ready"))

    def _setFileState(self, row, text, tip=""):
        item = self.filesTable.item(row, COL_STATE)
        item.setText(text)
        item.setToolTip(tip)

    def _setStateForWav(self, wavPath, text, tip=""):
        for row, item in enumerate(self._files):
            if item.wavPath is not None and str(item.wavPath) == str(wavPath):
                self._setFileState(row, text, tip)

    def _selectedFileRows(self):
        return sorted({index.row() for index in self.filesTable.selectedIndexes()})

    def _startFolder(self):
        return str(self._files[-1].annotationPath.parent) if self._files else ""

    def _chooseAnnotations(self):
        names, _ = QFileDialog.getOpenFileNames(
            self, self.tr("Add annotations"), self._startFolder(),
            self.tr("Annotations (*.txt);;All files (*)"))
        if names:
            self.addAnnotationFiles(names)

    def _chooseAudio(self):
        rows = self._selectedFileRows()
        if len(rows) != 1:
            return
        name, _ = QFileDialog.getOpenFileName(
            self, self.tr("Audio file of {name}").format(name=self._files[rows[0]].annotationPath.name),
            str(self._files[rows[0]].annotationPath.parent), self.tr("WAV files (*.wav *.WAV)"))
        if name:
            self.setAudio(rows[0], name)

    # --- compute -------------------------------------------------------------------------

    def gridSettings(self):
        """(coefUmbrals, seuils, tDetect) as set; ValueError if a grid is not valid."""
        coefs = gridValues(self.coefFrom.value(), self.coefTo.value(), self.coefStep.value())
        seuils = gridValues(self.seuilFrom.value(), self.seuilTo.value(), self.seuilStep.value())
        return coefs, seuils, self.toleranceSpin.value() / 1000

    def compute(self):
        """Make a new batch. Returns True if it is made at once (every run was already
        done), False if runs were started or nothing could be done."""
        if self.runner.isRunning():
            return False
        got = self._paramsProvider()
        if got is None:
            return False
        params, preset = got
        files = [item for item in self._files if item.ready]
        if not files:
            self._warn(self.tr("Add annotation files, each with its audio file, first."))
            return False
        try:
            coefs, seuils, tDetect = self.gridSettings()
        except ValueError:
            self._warn(self.tr("Each grid must go from a value to a larger or equal one."))
            return False
        if len(coefs) * len(seuils) > MAX_CELLS:
            self._warn(self.tr("The grid has more than {n} cells: take a larger step.").format(n=MAX_CELLS))
            return False

        batch = Batch(self._nextNumber, params, preset, files, coefs, seuils, tDetect)
        key = detectionKey(params)
        coefRun = min(coefs)
        toRun = []
        for item in files:
            if self._cache.get(key, item.wavPath, coefRun) is None and str(item.wavPath) not in toRun:
                toRun.append(str(item.wavPath))
        self._pending = (batch, key)
        if not toRun:
            self._finishBatch()
            return True

        self._stopping = False
        for path in toRun:
            self._setStateForWav(path, self.tr("Waiting"))
        self.statusLabel.setText(self.tr("Running the detector on {n} file(s) at {coef} × std…")
                                 .format(n=len(toRun), coef=f"{coefRun:g}"))
        self.runner.start(toRun, None, dataclasses.replace(params, coefUmbral=coefRun))
        self._refresh()
        return False

    def stop(self):
        self._stopping = True
        self.runner.requestStop()
        self.statusLabel.setText(self.tr("Stopping after the current file…"))

    def abort(self):
        self.runner.abort()

    def _onStarted(self, path):
        self._setStateForWav(path, self.tr("Running…"))

    def _onDone(self, path, n1, n2, nMerged, table):
        if self._pending is None:
            return
        batch, key = self._pending
        try:
            stereo = read_info(path).n_channels > 1
        except Exception as e:
            self._onFailed(path, f"{type(e).__name__}: {e}")
            return
        self._cache.put(key, path, CachedRun(min(batch.coefUmbrals), table, stereo))
        self._setStateForWav(path, self.tr("Computed"))

    def _onFailed(self, path, message):
        self._setStateForWav(path, self.tr("Error"), message)

    def _onFinished(self, nProcessed, seconds):
        if self._stopping:
            self._pending = None
            self.statusLabel.setText(self.tr("Stopped: no batch made. The files already run are kept."))
        else:
            self._finishBatch()
        self._refresh()

    def _onCrashed(self, code):
        self._pending = None
        self._refresh()
        QMessageBox.critical(self, self.window().windowTitle(),
                             self.tr("The computation stopped unexpectedly (code {code}).").format(code=code))

    def _finishBatch(self):
        batch, key = self._pending
        self._pending = None
        coefRun = min(batch.coefUmbrals)
        kept = [(item, self._cache.get(key, item.wavPath, coefRun)) for item in batch.files]
        kept = [(item, run) for item, run in kept if run is not None]
        left = len(batch.files) - len(kept)
        if not kept:
            self.statusLabel.setText(self.tr("No file could be processed: no batch made."))
            return
        batch.files = [item for item, _ in kept]
        batch.compute([run for _, run in kept])
        self._nextNumber += 1
        self._batches.append(batch)
        self._showBatch(batch)

        text = self.tr("Batch {n}: {files} file(s), {annotations} annotations.").format(
            n=batch.number, files=len(batch.files), annotations=batch.nAnnotations)
        best = batch.best()
        if best is not None:
            i, j = best
            text += " " + self.tr("Best F1 {f1} at {coef} × std, ratio {seuil}.").format(
                f1=rate(batch.f1[i, j]), coef=f"{batch.coefUmbrals[j]:g}", seuil=f"{batch.seuils[i]:g}")
        if left:
            text += " " + self.tr("{n} file(s) left out (error).").format(n=left)
        self.statusLabel.setText(text)
        self.tabs.setCurrentIndex(TAB_GRID)

    # --- grid ----------------------------------------------------------------------------

    def _cellTip(self, batch, i, j):
        return "\n".join([
            self.tr("Amplitude threshold {coef} × std, level ratio threshold {seuil}").format(
                coef=f"{batch.coefUmbrals[j]:g}", seuil=f"{batch.seuils[i]:g}"),
            self.tr("TP {tp}, FP {fp}, FN {fn}").format(
                tp=int(batch.tp[i, j]), fp=int(batch.fp[i, j]), fn=int(batch.fn[i, j])),
            self.tr("Precision {p}, recall {r}, F1 {f1}").format(
                p=rate(batch.precision[i, j]), r=rate(batch.recall[i, j]), f1=rate(batch.f1[i, j])),
        ])

    def _fillGrid(self):
        table = self.gridTable
        table.blockSignals(True)
        table.clear()
        batch = self._current
        if batch is None:
            table.setRowCount(0)
            table.setColumnCount(0)
            table.blockSignals(False)
            self._onCellChanged(-1, -1, -1, -1)
            return
        table.setRowCount(len(batch.seuils))
        table.setColumnCount(len(batch.coefUmbrals))
        table.setHorizontalHeaderLabels([f"{c:g}" for c in batch.coefUmbrals])
        table.setVerticalHeaderLabels([f"{s:g}" for s in batch.seuils])
        best, own = batch.best(), batch.runCell()
        bold = QFont(table.font())
        bold.setBold(True)
        black = QColor(0, 0, 0)
        for i in range(len(batch.seuils)):
            for j in range(len(batch.coefUmbrals)):
                marks = ("★ " if (i, j) == best else "") + ("• " if (i, j) == own else "")
                item = QTableWidgetItem(
                    f"{marks}F1 {rate(batch.f1[i, j])}\n"
                    f"P {rate(batch.precision[i, j])}  R {rate(batch.recall[i, j])}")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setBackground(f1Color(batch.f1[i, j]))
                item.setForeground(black)
                item.setToolTip(self._cellTip(batch, i, j))
                if (i, j) == best:
                    item.setFont(bold)
                table.setItem(i, j, item)
        table.resizeColumnsToContents()
        table.resizeRowsToContents()
        table.blockSignals(False)
        start = best or own or (0, 0)
        table.setCurrentCell(*start)
        self._onCellChanged(*start, -1, -1)

    def currentCell(self):
        """(i, j) of the cell selected in the grid, None if none."""
        if self._current is None:
            return None
        i, j = self.gridTable.currentRow(), self.gridTable.currentColumn()
        return (i, j) if i >= 0 and j >= 0 else None

    def selectCell(self, i, j):
        self.gridTable.setCurrentCell(i, j)

    def _onCellChanged(self, row, column, previousRow, previousColumn):
        batch = self._current
        if batch is None or row < 0 or column < 0:
            self.detailLabel.setText("")
            self.plot.select(None)
        else:
            self.detailLabel.setText(self._cellTip(batch, row, column).replace("\n", " · "))
            self.plot.select((batch.number, row, column))
        self._refresh()

    def useCurrentCell(self):
        cell = self.currentCell()
        if cell is not None:
            self.useParameters.emit(self._current.cellParameters(*cell))

    # --- curve ---------------------------------------------------------------------------

    def _point(self, batch, i, j):
        return (float(batch.recall[i, j]), float(batch.precision[i, j]), (batch.number, i, j),
                self.tr("Batch {n}").format(n=batch.number) + "\n" + self._cellTip(batch, i, j))

    def _drawCurve(self):
        self.plot.clear()
        mode = self.modeCombo.currentIndex()
        batch = self._current
        if mode == BEST_OF_BATCHES:
            for other in self._batches:
                width = len(other.coefUmbrals)
                points = [self._point(other, *divmod(k, width))
                          for k in paretoFront(other.recall, other.precision)]
                self.plot.addCurve(self.tr("Batch {n}").format(n=other.number),
                                   batchColor(other.number - 1), points)
        elif batch is not None and mode == BY_SEUIL:
            colors = orderedColors(len(batch.seuils))
            for i, seuil in enumerate(batch.seuils):
                points = [self._point(batch, i, j) for j in range(len(batch.coefUmbrals))]
                self.plot.addCurve(self.tr("ratio {seuil}").format(seuil=f"{seuil:g}"), colors[i], points)
        elif batch is not None:
            colors = orderedColors(len(batch.coefUmbrals))
            for j, coef in enumerate(batch.coefUmbrals):
                points = [self._point(batch, i, j) for i in range(len(batch.seuils))]
                self.plot.addCurve(self.tr("{coef} × std").format(coef=f"{coef:g}"), colors[j], points)
        cell = self.currentCell()
        self.plot.select(None if cell is None else (batch.number, *cell))

    def _onPointClicked(self, key):
        number, i, j = key
        if self._current is None or number != self._current.number:
            for batch in self._batches:
                if batch.number == number:
                    self._showBatch(batch)
                    break
        self.selectCell(i, j)

    def exportImage(self, path):
        self.plot.exportImage(path)

    def _chooseImage(self):
        start = Path(self._startFolder()) / "calibration.png"
        name, chosen = QFileDialog.getSaveFileName(
            self, self.tr("Export image"), str(start),
            self.tr("PNG image (*.png);;SVG image (*.svg)"))
        if not name:
            return
        if Path(name).suffix.lower() not in (".png", ".svg"):
            name += ".svg" if "svg" in chosen.lower() else ".png"
        try:
            self.exportImage(name)
        except Exception as e:
            self._warn(self.tr("The export failed:") + f"\n{e}")
            return
        self.statusLabel.setText(self.tr("Image written: {path}").format(path=name))

    # --- batches -------------------------------------------------------------------------

    def _showBatch(self, batch):
        self._current = batch
        self._fillGrid()
        self._drawCurve()
        self._refresh()

    def exportCsv(self, path):
        writePointsCsv(path, self._batches)

    def _chooseCsv(self):
        start = Path(self._startFolder()) / "calibration.csv"
        name, _ = QFileDialog.getSaveFileName(self, self.tr("Export CSV"), str(start),
                                              self.tr("CSV files (*.csv)"))
        if not name:
            return
        try:
            self.exportCsv(name)
        except OSError as e:
            self._warn(self.tr("The export failed:") + f"\n{e}")
            return
        self.statusLabel.setText(self.tr("CSV written: {path}").format(path=name))

    # --- internals -----------------------------------------------------------------------

    def _warn(self, text):
        QMessageBox.warning(self, self.window().windowTitle(), text)

    def _refresh(self):
        running = self.runner.isRunning()
        idle = not running
        rows = self._selectedFileRows()
        for widget in (self.addButton, self.toleranceSpin, self.coefFrom, self.coefTo, self.coefStep,
                       self.seuilFrom, self.seuilTo, self.seuilStep):
            widget.setEnabled(idle)
        self.removeButton.setEnabled(idle and bool(rows))
        self.audioButton.setEnabled(idle and len(rows) == 1)
        self.computeButton.setEnabled(idle and any(item.ready for item in self._files))
        self.stopButton.setEnabled(running)
        self.useButton.setEnabled(self.currentCell() is not None)
        self.exportImageButton.setEnabled(bool(self._batches))
        self.exportCsvButton.setEnabled(bool(self._batches))
