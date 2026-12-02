import sys
from pathlib import Path

from PIL import Image, ImageOps
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QListWidget, QListWidgetItem, QLabel, QSpinBox, QSlider,
    QCheckBox, QFileDialog, QMessageBox, QProgressBar, QGroupBox, QFrame,
    QSplitter, QAbstractItemView
)


SUPPORTED = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}



class ImageListWidget(QListWidget):
    files_dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)

        self.setStyleSheet("""
            QListWidget {
                background: #1b1f2b;
                border: 1px solid #303648;
                border-radius: 9px;
                padding: 8px;
            }
        """)

    def paintEvent(self, event):
        super().paintEvent(event)

        if self.count() == 0:
            from PySide6.QtGui import QPainter, QColor

            painter = QPainter(self.viewport())
            painter.setPen(QColor("#9299ad"))
            painter.drawText(
                self.viewport().rect(),
                Qt.AlignCenter,
                "Drop images here\nor click Add images"
            )
            painter.end()

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        paths = []

        for url in event.mimeData().urls():
            path = url.toLocalFile()

            if Path(path).is_file() and Path(path).suffix.lower() in SUPPORTED:
                paths.append(path)

        if paths:
            self.files_dropped.emit(paths)

        event.acceptProposedAction()

class ProcessingWorker(QThread):
    progress_changed = Signal(int)
    file_finished = Signal(str, str, int, int, int)  # source, output, before, after, index
    error_occurred = Signal(str)
    all_finished = Signal(int, int)

    def __init__(self, files, output_dir, quality, resize_enabled,
                 target_width, target_height, keep_ratio):
        super().__init__()
        self.files = files
        self.output_dir = Path(output_dir)
        self.quality = quality
        self.resize_enabled = resize_enabled
        self.target_width = target_width
        self.target_height = target_height
        self.keep_ratio = keep_ratio

    def run(self):
        success = 0
        total = len(self.files)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        for index, source_path in enumerate(self.files, start=1):
            try:
                with Image.open(source_path) as opened:
                    image = ImageOps.exif_transpose(opened)
                    image.load()
                    before_size = Path(source_path).stat().st_size

                    if self.resize_enabled:
                        if self.keep_ratio:
                            image.thumbnail(
                                (self.target_width, self.target_height),
                                Image.Resampling.LANCZOS
                            )
                        else:
                            image = image.resize(
                                (self.target_width, self.target_height),
                                Image.Resampling.LANCZOS
                            )

                    # Keep transparency where available; otherwise use RGB.
                    if image.mode not in ("RGB", "RGBA"):
                        if "transparency" in image.info:
                            image = image.convert("RGBA")
                        else:
                            image = image.convert("RGB")

                    stem = Path(source_path).stem
                    output_path = self.output_dir / f"{stem}.webp"
                    suffix = 2
                    while output_path.exists():
                        output_path = self.output_dir / f"{stem}_{suffix}.webp"
                        suffix += 1

                    image.save(output_path, "WEBP", quality=self.quality, method=6)
                    after_size = output_path.stat().st_size
                    success += 1
                    self.file_finished.emit(
                        source_path, str(output_path), before_size, after_size, index
                    )
            except Exception as exc:
                self.error_occurred.emit(f"{Path(source_path).name}: {exc}")

            self.progress_changed.emit(int(index * 100 / total))

        self.all_finished.emit(success, total)


class PreviewPanel(QFrame):
    def __init__(self, title):
        super().__init__()
        self.setObjectName("previewPanel")
        layout = QVBoxLayout(self)
        self.title = QLabel(title)
        self.title.setObjectName("previewTitle")
        self.image_label = QLabel("Select an image")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setMinimumSize(180, 190)
        self.image_label.setObjectName("previewImage")
        self.info = QLabel("")
        self.info.setObjectName("muted")
        self.info.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title)
        layout.addWidget(self.image_label, 1)
        layout.addWidget(self.info)

    def show_image(self, path, info_text=""):
        pixmap = QPixmap(path)
        if pixmap.isNull():
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("Preview unavailable")
        else:
            self.image_label.setText("")
            self.image_label.setPixmap(
                pixmap.scaled(
                    self.image_label.size(),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation
                )
            )
        self.info.setText(info_text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        current = self.image_label.pixmap()
        if current and not current.isNull():
            self.image_label.setPixmap(
                current.scaled(
                    self.image_label.size(),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation
                )
            )


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PixelForge | Image Converter & Optimizer")
        self.resize(1120, 760)
        self.files = []
        self.last_output = {}
        self.worker = None
        self.output_dir = str(Path.home() / "PixelForge_Output")
        self.errors = []

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(14)

        header = QHBoxLayout()
        heading_box = QVBoxLayout()
        title = QLabel("PixelForge")
        title.setObjectName("mainTitle")
        subtitle = QLabel("Convert  •  Resize  •  Optimize")
        subtitle.setObjectName("muted")
        heading_box.addWidget(title)
        heading_box.addWidget(subtitle)
        header.addLayout(heading_box)
        header.addStretch()
        self.add_button = QPushButton("+  Add images")
        self.add_button.setObjectName("primaryButton")
        header.addWidget(self.add_button)
        root.addLayout(header)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 8, 0)
        queue_title = QLabel("IMAGE QUEUE")
        queue_title.setObjectName("sectionTitle")
        left_layout.addWidget(queue_title)
        self.file_list = ImageListWidget()
        self.file_list.setMinimumWidth(320)
        
        left_layout.addWidget(self.file_list, 1)

        queue_actions = QHBoxLayout()
        self.remove_button = QPushButton("Remove selected")
        self.clear_button = QPushButton("Clear queue")
        queue_actions.addWidget(self.remove_button)
        queue_actions.addWidget(self.clear_button)
        left_layout.addLayout(queue_actions)
        splitter.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(8, 0, 0, 0)

        previews = QHBoxLayout()
        self.original_preview = PreviewPanel("ORIGINAL")
        self.output_preview = PreviewPanel("WEBP OUTPUT")
        previews.addWidget(self.original_preview)
        previews.addWidget(self.output_preview)
        right_layout.addLayout(previews, 1)

        settings_grid = QGridLayout()
        settings_grid.setSpacing(10)

        quality_group = QGroupBox("WebP quality")
        quality_layout = QVBoxLayout(quality_group)
        quality_row = QHBoxLayout()
        self.quality_slider = QSlider(Qt.Horizontal)
        self.quality_slider.setRange(1, 100)
        self.quality_slider.setValue(85)
        self.quality_value = QLabel("85")
        self.quality_value.setMinimumWidth(28)
        quality_row.addWidget(self.quality_slider, 1)
        quality_row.addWidget(self.quality_value)
        quality_layout.addLayout(quality_row)
        quality_hint = QLabel("Higher quality usually creates a larger file.")
        quality_hint.setObjectName("muted")
        quality_layout.addWidget(quality_hint)
        settings_grid.addWidget(quality_group, 0, 0)

        resize_group = QGroupBox("Resize")
        resize_layout = QGridLayout(resize_group)
        self.resize_enabled = QCheckBox("Enable resizing")
        self.resize_enabled.setChecked(False)
        self.width_spin = QSpinBox()
        self.height_spin = QSpinBox()
        for spin, value in ((self.width_spin, 1920), (self.height_spin, 1080)):
            spin.setRange(1, 20000)
            spin.setValue(value)
        self.keep_ratio = QCheckBox("Keep aspect ratio (fit inside)")
        self.keep_ratio.setChecked(True)
        resize_layout.addWidget(self.resize_enabled, 0, 0, 1, 2)
        resize_layout.addWidget(QLabel("Width"), 1, 0)
        resize_layout.addWidget(self.width_spin, 1, 1)
        resize_layout.addWidget(QLabel("Height"), 2, 0)
        resize_layout.addWidget(self.height_spin, 2, 1)
        resize_layout.addWidget(self.keep_ratio, 3, 0, 1, 2)
        settings_grid.addWidget(resize_group, 0, 1)
        right_layout.addLayout(settings_grid)

        output_group = QGroupBox("Output folder")
        output_layout = QHBoxLayout(output_group)
        self.output_label = QLabel(self.output_dir)
        self.output_label.setObjectName("muted")
        self.output_label.setWordWrap(True)
        self.folder_button = QPushButton("Choose folder")
        output_layout.addWidget(self.output_label, 1)
        output_layout.addWidget(self.folder_button)
        right_layout.addWidget(output_group)

        splitter.addWidget(right)
        splitter.setSizes([380, 700])
        root.addWidget(splitter, 1)

        self.progress = QProgressBar()
        self.progress.setValue(0)
        root.addWidget(self.progress)

        footer = QHBoxLayout()
        self.status_label = QLabel("Ready — add images to get started.")
        self.status_label.setObjectName("muted")
        self.convert_button = QPushButton("Convert & Optimize")
        self.convert_button.setObjectName("primaryButton")
        self.convert_button.setMinimumHeight(44)
        footer.addWidget(self.status_label, 1)
        footer.addWidget(self.convert_button)
        root.addLayout(footer)

        self.add_button.clicked.connect(self.add_images)
        self.file_list.files_dropped.connect(self.add_paths)
        self.file_list.itemSelectionChanged.connect(self.update_original_preview)
        self.remove_button.clicked.connect(self.remove_selected)
        self.clear_button.clicked.connect(self.clear_queue)
        self.folder_button.clicked.connect(self.choose_folder)
        self.quality_slider.valueChanged.connect(
            lambda value: self.quality_value.setText(str(value))
        )
        self.convert_button.clicked.connect(self.start_processing)

        self.setStyleSheet("""
            QMainWindow, QWidget {
                background: #11131a; color: #e8eaf2;
                font-family: "Segoe UI"; font-size: 10pt;
            }
            QLabel#mainTitle { font-size: 27pt; font-weight: 750; color: #ffffff; }
            QLabel#muted { color: #9299ad; }
            QLabel#sectionTitle { color: #a9b0c5; font-size: 9pt; font-weight: 700; }
            QListWidget {
                background: #1b1f2b; border: 1px solid #303648;
                border-radius: 9px; padding: 8px;
            }
            QListWidget::item { padding: 9px; border-bottom: 1px solid #292e3d; }
            QListWidget::item:selected { background: #393260; border-radius: 5px; }
            QGroupBox {
                border: 1px solid #303648; border-radius: 9px;
                margin-top: 10px; padding: 12px 9px 9px; font-weight: 600;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
            QPushButton {
                background: #282d3c; border: 1px solid #3a4155;
                border-radius: 7px; padding: 9px 12px;
            }
            QPushButton:hover { background: #363d52; }
            QPushButton:disabled { color: #666b7b; }
            QPushButton#primaryButton {
                background: #7058e8; border: none; color: white;
                font-weight: 700; padding: 11px 20px;
            }
            QPushButton#primaryButton:hover { background: #806cf0; }
            QSpinBox {
                background: #1b1f2b; border: 1px solid #303648;
                border-radius: 6px; padding: 5px;
            }
            QSlider::groove:horizontal { height: 6px; background: #34394a; border-radius: 3px; }
            QSlider::handle:horizontal {
                background: #8b78ff; width: 16px; margin: -5px 0; border-radius: 8px;
            }
            QCheckBox { spacing: 7px; color: #b9bfd0; }
            QProgressBar {
                background: #1b1f2b; border: 1px solid #303648;
                border-radius: 6px; height: 15px; text-align: center;
            }
            QProgressBar::chunk { background: #7058e8; border-radius: 5px; }
            QFrame#previewPanel {
                background: #1b1f2b; border: 1px solid #303648; border-radius: 9px;
            }
            QLabel#previewTitle { color: #a9b0c5; font-size: 9pt; font-weight: 700; }
            QLabel#previewImage { background: #151821; border-radius: 6px; color: #777f94; }
        """)

    def add_images(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select images", str(Path.home()),
            "Images (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp)"
        )
        self.add_paths(paths)

    def add_paths(self, paths):
        existing = set(self.files)
        for path in paths:
            p = str(Path(path))
            if Path(p).is_file() and Path(p).suffix.lower() in SUPPORTED and p not in existing:
                self.files.append(p)
                self.file_list.addItem(QListWidgetItem(Path(p).name))
                self.file_list.item(self.file_list.count() - 1).setToolTip(p)
                existing.add(p)
        self.status_label.setText(f"{len(self.files)} image(s) in queue")
        if self.file_list.count() and not self.file_list.selectedItems():
            self.file_list.setCurrentRow(0)

    def selected_path(self):
        row = self.file_list.currentRow()
        return self.files[row] if 0 <= row < len(self.files) else None

    def update_original_preview(self):
        path = self.selected_path()
        if path:
            try:
                with Image.open(path) as image:
                    w, h = image.size
                size = Path(path).stat().st_size
                self.original_preview.show_image(
                    path, f"{w} × {h} px  •  {format_bytes(size)}"
                )
                output = self.last_output.get(path)
                if output and Path(output).exists():
                    with Image.open(output) as image:
                        ow, oh = image.size
                    self.output_preview.show_image(
                        output, f"{ow} × {oh} px  •  {format_bytes(Path(output).stat().st_size)}"
                    )
                else:
                    self.output_preview.image_label.setPixmap(QPixmap())
                    self.output_preview.image_label.setText("Not converted yet")
                    self.output_preview.info.setText("")
            except Exception as exc:
                self.status_label.setText(f"Preview error: {exc}")

    def remove_selected(self):
        rows = sorted((self.file_list.row(item) for item in self.file_list.selectedItems()), reverse=True)
        for row in rows:
            self.file_list.takeItem(row)
            del self.files[row]
        self.status_label.setText(f"{len(self.files)} image(s) in queue")
        self.update_original_preview()

    def clear_queue(self):
        self.files.clear()
        self.file_list.clear()
        self.original_preview.image_label.setPixmap(QPixmap())
        self.original_preview.image_label.setText("Select an image")
        self.original_preview.info.clear()
        self.output_preview.image_label.setPixmap(QPixmap())
        self.output_preview.image_label.setText("Select an image")
        self.output_preview.info.clear()
        self.status_label.setText("Queue cleared")

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose output folder", self.output_dir)
        if folder:
            self.output_dir = folder
            self.output_label.setText(folder)

    def start_processing(self):
        if not self.files:
            QMessageBox.information(self, "No images", "Please add images first.")
            return
        self.errors = []
        self.progress.setValue(0)
        self.convert_button.setEnabled(False)
        self.add_button.setEnabled(False)
        self.status_label.setText("Processing images...")

        self.worker = ProcessingWorker(
            list(self.files), self.output_dir, self.quality_slider.value(),
            self.resize_enabled.isChecked(), self.width_spin.value(),
            self.height_spin.value(), self.keep_ratio.isChecked()
        )
        self.worker.progress_changed.connect(self.progress.setValue)
        self.worker.file_finished.connect(self.on_file_finished)
        self.worker.error_occurred.connect(self.errors.append)
        self.worker.all_finished.connect(self.on_all_finished)
        self.worker.start()

    def on_file_finished(self, source, output, before, after, index):
        self.last_output[source] = output
        if source == self.selected_path():
            self.update_original_preview()
        saved = before - after
        if before > 0:
            percent = (saved / before) * 100
            result = f"{percent:.1f}% smaller" if saved >= 0 else f"{abs(percent):.1f}% larger"
        else:
            result = "size unavailable"
        self.status_label.setText(
            f"Processed {index}/{len(self.files)}  •  {format_bytes(before)} → "
            f"{format_bytes(after)}  •  {result}"
        )

    def on_all_finished(self, success, total):
        self.convert_button.setEnabled(True)
        self.add_button.setEnabled(True)
        message = f"Finished: {success} of {total} image(s) converted.\n\nOutput folder:\n{self.output_dir}"
        if self.errors:
            message += "\n\nErrors:\n" + "\n".join(self.errors[:15])
            if len(self.errors) > 15:
                message += f"\n...and {len(self.errors) - 15} more."
        self.status_label.setText(f"Done — {success}/{total} successful")
        QMessageBox.information(self, "PixelForge", message)


def format_bytes(size):
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PixelForge")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
