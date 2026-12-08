"""Keeping combo boxes and labels from widening the panel; a search for the op picker.

Qt sizes a combo box to its longest entry, the first time it is shown. A layer
combo's entries are layer names, and a microscope's filenames run past a
hundred characters -- so one of them, open when an op's inputs were built,
held the dock open across half of napari. Nothing about the panel can be made
narrower than its widest combo.

Every combo in the panel is instead sized to a few characters' worth and
stretched by the layout from there. A long entry is cut off in the box itself
and shown whole in the drop-down, and the box's tooltip is left alone: magicgui
puts the parameter's documentation there.
"""

from __future__ import annotations

from typing import Any

from qtpy.QtCore import QEvent, QObject, QPoint, Qt
from qtpy.QtWidgets import (
    QComboBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

#: How many characters a combo box asks room for, at the least.
MIN_CHARS = 12


def compact(widget: Any) -> None:
    """Keep the combo boxes and labels under *widget* from setting its width.

    Combos are sized to MIN_CHARS rather than their longest entry, and labels
    wrap rather than stretching to their longest line -- a plan's warning or
    an op's note runs to 80 characters, and an unwrapped one is as wide as a
    filename in a combo.

    *widget* is a magicgui widget or a QWidget. Safe to call repeatedly, which
    is how it is used: after each rebuild of the widgets underneath.
    """
    native = getattr(widget, "native", widget)
    for combo in native.findChildren(QComboBox):
        combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        combo.setMinimumContentsLength(MIN_CHARS)
        # In the drop-down, keep both ends of a long name: filenames that
        # differ only at the end ("..._8bit") must still be told apart.
        combo.view().setTextElideMode(Qt.TextElideMode.ElideMiddle)
    for label in native.findChildren(QLabel):
        label.setWordWrap(True)


class _Search(QWidget):
    """A search box over a combo's entries, in the manner of napari's command
    palette: type, see the matching entries underneath, pick one.

    The combo itself stays read-only, so it can only ever hold a real entry.
    Clicking it, or typing while it has focus, opens this instead of Qt's own
    drop-down; Up/Down move, Enter or a click picks, Escape or clicking
    elsewhere leaves the combo as it was.

    NB: an event filter rather than an override of showPopup, because the
    combo is magicgui's, and reassigning a method on an instance is not seen
    by Qt under PySide. And methods for slots, not closures: under PyQt6 a
    nested function connected to a signal was freed by the next garbage
    collection, and the signal then crashed the process.
    """

    def __init__(self, combo: QComboBox) -> None:
        super().__init__(combo, Qt.WindowType.Popup)
        self._combo = combo
        self._line = QLineEdit(self)
        self._line.setPlaceholderText("Type to search...")
        self._list = QListWidget(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.addWidget(self._line)
        layout.addWidget(self._list)

        self._line.textChanged.connect(self._filter)
        self._list.itemClicked.connect(self._pick)
        self._line.installEventFilter(self)
        combo.installEventFilter(self)

    def open(self, text: str = "") -> None:
        combo = self._combo
        self.move(combo.mapToGlobal(QPoint(0, 0)))
        self.resize(max(combo.width(), 350), 320)
        self._line.setText(text)
        self._filter(text)
        self.show()
        self._line.setFocus()

    def _filter(self, text: str) -> None:
        """List the entries containing every word typed, in any case."""
        words = text.lower().split()
        self._list.clear()
        for i in range(self._combo.count()):
            entry = self._combo.itemText(i)
            if all(word in entry.lower() for word in words):
                self._list.addItem(entry)
        self._list.setCurrentRow(0)

    def _pick(self, item: QListWidgetItem | None) -> None:
        if item is not None:
            self._combo.setCurrentIndex(self._combo.findText(item.text()))
        self.hide()
        self._combo.setFocus()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        kind = event.type()
        if obj is self._combo:
            if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
                if event.button() == Qt.MouseButton.LeftButton:
                    self.open()
                    return True
            elif kind == QEvent.Type.KeyPress:
                if event.text().strip():
                    self.open(event.text())
                    return True
                if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_F4, Qt.Key.Key_Down):
                    self.open()
                    return True
        elif obj is self._line and kind == QEvent.Type.KeyPress:
            key = event.key()
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                step = -1 if key == Qt.Key.Key_Up else 1
                row = self._list.currentRow() + step
                self._list.setCurrentRow(max(0, min(row, self._list.count() - 1)))
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._pick(self._list.currentItem())
                return True
            if key == Qt.Key.Key_Escape:
                self._pick(None)
                return True
        return False


def make_searchable(widget: Any) -> None:
    """Make a combo box open a type-to-search list instead of its drop-down.

    *widget* is a magicgui widget or a QComboBox.
    """
    combo: QComboBox = getattr(widget, "native", widget)
    # Kept on the combo as well as parented to it, so that nothing collects
    # the Python side while the combo lives.
    combo._skopkit_search = _Search(combo)
