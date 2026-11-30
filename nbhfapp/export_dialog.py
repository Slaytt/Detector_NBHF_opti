"""Export dialog: which files to write from the results of the last run, and where.

The dialog only collects choices; export.exportRuns writes the files.
"""
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton, QVBoxLayout,
)

from nbhfapp.export import CLICKS, TRAINS, ExportOptions


def bilanHeaderText(params):
    """Header of the exported BilanTot.txt, in the language of the interface.

    The five lines and the number formats of A (%f for seuil, %d for the others),
    only the words change: the lines below the header stay those of A.
    """
    return (
        QCoreApplication.translate(
            "BilanTot",
            "Level ratio threshold: {seuil}, amplitude threshold (× std) {coef}, "
            "filter low cut-off {low} Hz, filter high cut-off {high} Hz,")
        .format(seuil="%f" % params.seuil, coef="%d" % params.coefUmbral,
                low="%d" % params.fcutLow, high="%d" % params.fcutHigh) + "\n"
        + QCoreApplication.translate(
            "BilanTot", "Click band {f1clic} - {f2clic} Hz, reference band {f1} - {f2} Hz")
        .format(f1clic="%d" % params.f1clic, f2clic="%d" % params.f2clic,
                f1="%d" % params.f1, f2="%d" % params.f2) + "  \n"
        + "  \n"
        + " " + QCoreApplication.translate("BilanTot", "Detections:") + " \n"
        + " \t ".join((QCoreApplication.translate("BilanTot", "File"),
                        QCoreApplication.translate("BilanTot", "channel 1"),
                        QCoreApplication.translate("BilanTot", "channel 2"),
                        QCoreApplication.translate("BilanTot", "total"))) + " \n"
    )


class ExportDialog(QDialog):
    def __init__(self, parent, nFiles, seuil, tFusion, folder):
        """seuil, tFusion: those of the run."""
        super().__init__(parent)
        self.setWindowTitle(self.tr("Export"))

        self.summaryLabel = QLabel(self.tr(
            "{n} file(s), with level ratio threshold {seuil} and channel merge {fusion} ms.")
            .format(n=nFiles, seuil="%g" % seuil, fusion="%g" % (tFusion * 1000)))
        self.summaryLabel.setWordWrap(True)

        self.ravenCheck = QCheckBox(self.tr("Raven selection tables"))
        self.ravenCheck.setChecked(True)
        self.clicksRadio = QRadioButton(self.tr("One click per line"))
        self.clicksRadio.setChecked(True)
        self.trainsRadio = QRadioButton(self.tr("Clicks grouped in trains, largest gap"))
        self.gapSpin = QDoubleSpinBox()
        self.gapSpin.setRange(0.01, 60)
        self.gapSpin.setDecimals(2)
        self.gapSpin.setSingleStep(0.1)
        self.gapSpin.setValue(0.5)
        self.gapSpin.setSuffix(" s")
        trains = QHBoxLayout()
        trains.addWidget(self.trainsRadio)
        trains.addWidget(self.gapSpin)
        trains.addStretch()
        ravenOptions = QVBoxLayout()
        ravenOptions.setContentsMargins(24, 0, 0, 0)
        ravenOptions.addWidget(self.clicksRadio)
        ravenOptions.addLayout(trains)

        self.resCheck = QCheckBox(self.tr("Detection dates (Res_*.txt) and summary (BilanTot.txt)"))

        self.folderEdit = QLineEdit(str(folder))
        self.folderButton = QPushButton(self.tr("Choose…"))
        self.folderButton.clicked.connect(self._chooseFolder)
        folderRow = QHBoxLayout()
        folderRow.addWidget(self.folderEdit, 1)
        folderRow.addWidget(self.folderButton)
        form = QFormLayout()
        form.addRow(self.tr("Folder:"), folderRow)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(self.tr("Export"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.summaryLabel)
        layout.addWidget(self.ravenCheck)
        layout.addLayout(ravenOptions)
        layout.addWidget(self.resCheck)
        layout.addLayout(form)
        layout.addWidget(self.buttons)

        for box in (self.ravenCheck, self.resCheck):
            box.toggled.connect(self._refresh)
        self.trainsRadio.toggled.connect(self._refresh)
        self.folderEdit.textChanged.connect(self._refresh)
        self._refresh()

    def options(self):
        return ExportOptions(
            res=self.resCheck.isChecked(),
            raven=self.ravenCheck.isChecked(),
            ravenMode=TRAINS if self.trainsRadio.isChecked() else CLICKS,
            maxGap=self.gapSpin.value(),
        )

    def folder(self):
        return self.folderEdit.text().strip()

    def _refresh(self):
        raven = self.ravenCheck.isChecked()
        self.clicksRadio.setEnabled(raven)
        self.trainsRadio.setEnabled(raven)
        self.gapSpin.setEnabled(raven and self.trainsRadio.isChecked())
        something = raven or self.resCheck.isChecked()
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(something and bool(self.folder()))

    def _chooseFolder(self):
        folder = QFileDialog.getExistingDirectory(self, self.tr("Export"), self.folder())
        if folder:
            self.folderEdit.setText(folder)
