"""The precision-recall plot of the calibration (pyqtgraph).

The widget only draws what it is given: curves made of points, each point carrying a
key (batch number, row, column) and a tooltip text. A click on a point emits its key.
White background and dark axes, so an exported figure can go as it is in a report.
The view frames the points (within 0–1); the mouse zooms and pans.
"""
import pyqtgraph as pg
import pyqtgraph.exporters  # noqa: F401  (pg.exporters is not loaded by pyqtgraph itself)
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import QVBoxLayout, QWidget

# categorical colours, for batches
BATCH_COLORS = ["#4269d0", "#efb118", "#ff725c", "#6cc5b0", "#3ca951",
                "#ff8ab7", "#a463f2", "#97bbf5", "#9c6b4e", "#9498a0"]
AXIS_COLOR = "#333333"
SELECTED_COLOR = "#d62728"
EXPORT_SIZE = (900, 700)            # pixels of an exported figure (PNG at twice this width)
MARGIN = 0.04
LEGEND_LINES = 4


def batchColor(k):
    return QColor(BATCH_COLORS[k % len(BATCH_COLORS)])


def orderedColors(n):
    """n colours of a sequential map (viridis, cut before its pale yellow), for curves
    of an ordered parameter."""
    cmap = pg.colormap.get("viridis")
    if n == 1:
        return [cmap.map(0.4, mode=pg.ColorMap.QCOLOR)]
    return [cmap.map(0.85 * k / (n - 1), mode=pg.ColorMap.QCOLOR) for k in range(n)]


def _newPlotWidget():
    widget = pg.PlotWidget(background="w")
    item = widget.getPlotItem()
    item.showGrid(x=True, y=True, alpha=0.25)
    item.setMenuEnabled(False)
    item.setLimits(xMin=-MARGIN, xMax=1 + MARGIN, yMin=-MARGIN, yMax=1 + MARGIN)
    for name in ("left", "bottom"):
        axis = item.getAxis(name)
        axis.setPen(pg.mkPen(AXIS_COLOR))
        axis.setTextPen(pg.mkPen(AXIS_COLOR))
    return widget


class PrecisionRecallPlot(QWidget):
    pointClicked = Signal(object)           # key of the point

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plotWidget = _newPlotWidget()
        self.plotItem = self.plotWidget.getPlotItem()
        self._labels = ("", "")
        self._curves = []                   # (name, color, points, dashed), as given
        self._points = {}                   # key -> (x, y)
        self._selectedKey = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.plotWidget)
        self.clear()

    def setLabels(self, x, y):
        self._labels = (x, y)
        self.plotItem.setLabel("bottom", x, color=AXIS_COLOR)
        self.plotItem.setLabel("left", y, color=AXIS_COLOR)

    def clear(self):
        self._curves = []
        self._points = {}
        self._selectedKey = None
        self._draw(self.plotWidget, interactive=True)

    def addCurve(self, name, color, points, dashed=False):
        """points: [(recall, precision, key, tooltip)]; NaN points are left out."""
        points = [p for p in points if p[0] == p[0] and p[1] == p[1]]
        if not points:
            return
        self._curves.append((name, QColor(color), points, dashed))
        for x, y, key, _ in points:
            self._points[key] = (x, y)
        self._draw(self.plotWidget, interactive=True)

    def select(self, key):
        """Ring the point of key (nothing if it is not drawn)."""
        self._selectedKey = key if key in self._points else None
        x, y = self._points.get(self._selectedKey, (None, None))
        self._selected.setData([] if x is None else [x], [] if y is None else [y])

    def keys(self):
        return list(self._points)

    def exportImage(self, path):
        """PNG (or any image format Qt writes) or SVG, by the extension of path. The
        figure has its own size, whatever the size of the panel."""
        widget = _newPlotWidget()
        widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        widget.resize(*EXPORT_SIZE)
        widget.show()                       # laid out, never on screen
        item = widget.getPlotItem()
        item.setLabel("bottom", self._labels[0], color=AXIS_COLOR)
        item.setLabel("left", self._labels[1], color=AXIS_COLOR)
        self._draw(widget, interactive=False)
        item.setRange(rect=self.plotItem.viewRect(), padding=0)
        path = str(path)
        try:
            if path.lower().endswith(".svg"):
                self._exportSvg(widget, path)
            else:
                exporter = pg.exporters.ImageExporter(item)
                exporter.parameters()["width"] = 2 * EXPORT_SIZE[0]
                exporter.export(path)
        finally:
            widget.close()
            widget.deleteLater()

    # --- internals -------------------------------------------------------------------

    def _draw(self, widget, interactive):
        item = widget.getPlotItem()
        item.clear()
        legend = item.legend or item.addLegend(offset=(10, -10), labelTextColor=AXIS_COLOR,
                                               labelTextSize="10pt", brush=pg.mkBrush(255, 255, 255, 220))
        legend.clear()
        # bottom left, where precision-recall curves seldom go; 4 lines at most so it
        # fits a low panel
        legend.setColumnCount(max(1, -(-len(self._curves) // LEGEND_LINES)))
        for name, color, points, dashed in self._curves:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            style = Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine
            item.addItem(pg.PlotCurveItem(xs, ys, pen=pg.mkPen(color, width=2, style=style)))
            options = dict(size=8, symbol="o", pen=pg.mkPen(color), brush=pg.mkBrush(color))
            if interactive:
                tips = {p[2]: p[3] for p in points}
                options.update(data=[p[2] for p in points], hoverable=True, hoverSize=11,
                               tip=lambda x, y, data, tips=tips: tips.get(data, ""))
            scatter = pg.ScatterPlotItem(xs, ys, **options)
            if interactive:
                scatter.sigClicked.connect(self._onClicked)
            item.addItem(scatter)
            legend.addItem(scatter, name)

        selected = pg.ScatterPlotItem(size=17, symbol="o", pen=pg.mkPen(SELECTED_COLOR, width=2.5),
                                      brush=None)
        selected.setZValue(10)
        if self._selectedKey in self._points:
            x, y = self._points[self._selectedKey]
            selected.setData([x], [y])
        item.addItem(selected)
        if interactive:
            self._selected = selected
            self._frame()

    def _frame(self):
        """Frame the points, with a margin, within 0–1; the whole square if none."""
        if not self._points:
            self.plotItem.setRange(xRange=(0, 1), yRange=(0, 1), padding=MARGIN)
            return
        xs = [x for x, _ in self._points.values()]
        ys = [y for _, y in self._points.values()]
        span = 0.1
        x0, x1 = max(0.0, min(xs) - span), min(1.0, max(xs) + span)
        y0, y1 = max(0.0, min(ys) - span), min(1.0, max(ys) + span)
        self.plotItem.setRange(xRange=(x0, x1), yRange=(y0, y1), padding=MARGIN)

    @staticmethod
    def _exportSvg(widget, path):
        # pyqtgraph's SVGExporter fails with Qt 6.12 (it parses the SVG Qt writes); the
        # scene drawn on a QSvgGenerator stays vector graphics
        rect = widget.getPlotItem().sceneBoundingRect()
        target = QRectF(0, 0, rect.width(), rect.height())
        generator = QSvgGenerator()
        generator.setFileName(path)
        generator.setSize(QSize(int(rect.width()), int(rect.height())))
        generator.setViewBox(target)
        generator.setTitle("Precision-recall")
        painter = QPainter(generator)
        try:
            painter.fillRect(target, QColor("white"))
            widget.scene().render(painter, target, rect)
        finally:
            painter.end()

    def _onClicked(self, scatter, points, event=None):
        if len(points):
            self.pointClicked.emit(points[0].data())
