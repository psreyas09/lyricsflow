"""Draw decoded video frames when Qt Quick uses its software renderer."""

from ..qt import Property, Signal, QtCore, QtGui, QtMultimedia, QtQuick


class SoftwareVideoFrame(QtQuick.QQuickPaintedItem):
    supported = Property(bool, lambda self: QtMultimedia is not None, constant=True)
    sinkChanged = Signal()
    hasFrameChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sink = None
        self._image = QtGui.QImage()

    @Property(QtCore.QObject, notify=sinkChanged)
    def sink(self):
        return self._sink

    @sink.setter
    def sink(self, sink):
        if self._sink == sink:
            return
        if self._sink is not None:
            self._sink.videoFrameChanged.disconnect(self.receive_frame)
        self._sink = sink
        if sink is not None:
            sink.videoFrameChanged.connect(self.receive_frame)
        self.sinkChanged.emit()

    @Property(bool, notify=hasFrameChanged)
    def hasFrame(self):
        return not self._image.isNull()

    def receive_frame(self, frame):
        had_frame = self.hasFrame
        self._image = frame.toImage() if frame.isValid() else QtGui.QImage()
        if self.hasFrame != had_frame:
            self.hasFrameChanged.emit()
        self.update()

    def paint(self, painter):
        image = self._image
        if image.isNull() or not self.width() or not self.height():
            return
        scale = max(self.width() / image.width(), self.height() / image.height())
        width = self.width() / scale
        height = self.height() / scale
        crop = QtCore.QRectF((image.width() - width) / 2, (image.height() - height) / 2, width, height)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(self.boundingRect(), image, crop)
