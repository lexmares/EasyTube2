from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
    QGroupBox, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QSlider, QLabel,
    QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt, Signal

from easytube.core.system_check import clean_path
from easytube.gui.sizing import available_screen_size, fit_size
from easytube.core.config import (
    AUDIO_FORMATS, JS_RUNTIMES, VIDEO_CONTAINERS, VIDEO_HEIGHTS, Settings,
)

_JS_LABELS = {"auto": "Automático (Deno, luego Node)", "deno": "Solo Deno", "node": "Solo Node.js"}


class _PathPicker(QWidget):
    picked = Signal()  # se eligió algo con "Examinar…"

    def __init__(self, value: str, pick_file: bool = False, placeholder: str = ""):
        super().__init__()
        self.edit = QLineEdit(value)
        self.edit.setPlaceholderText(placeholder)
        button = QPushButton("Examinar…")
        button.clicked.connect(self._browse)
        self._pick_file = pick_file
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.edit, 1)
        layout.addWidget(button)

    def _browse(self) -> None:
        if self._pick_file:
            path, _ = QFileDialog.getOpenFileName(self, "Selecciona el ejecutable", self.edit.text())
        else:
            path = QFileDialog.getExistingDirectory(self, "Selecciona una carpeta", self.edit.text())
        if path:
            self.edit.setText(path)
            self.picked.emit()

    def value(self) -> str:
        return self.edit.text().strip()


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Configuración")
        self.setMinimumWidth(480)
        self._original = settings

        # --- Audio
        self.audio_format = QComboBox()
        self.audio_format.addItems([f.upper() for f in AUDIO_FORMATS])
        self.audio_format.setCurrentIndex(AUDIO_FORMATS.index(settings.audio_format))

        self.audio_quality = QSlider(Qt.Orientation.Horizontal)
        self.audio_quality.setRange(0, 10)
        self.audio_quality.setInvertedAppearance(True)  # derecha = mejor
        self.audio_quality.setValue(settings.audio_quality)
        self.quality_label = QLabel()
        self.audio_quality.valueChanged.connect(self._update_quality_label)
        self._update_quality_label(settings.audio_quality)
        quality_row = QWidget()
        q = QHBoxLayout(quality_row)
        q.setContentsMargins(0, 0, 0, 0)
        q.addWidget(self.audio_quality, 1)
        q.addWidget(self.quality_label)

        self.normalize_audio = QCheckBox("Normalizar volumen (todas las canciones al mismo nivel)")
        self.normalize_audio.setToolTip(
            "Ajusta cada canción a -14 LUFS, el nivel que usan Spotify y YouTube. "
            "Vuelve a codificar el audio con calidad alta; tarda unos segundos más por canción.")
        self.normalize_audio.setChecked(settings.normalize_audio)
        audio_box = QGroupBox("Audio")
        f = QFormLayout(audio_box)
        f.addRow("Formato:", self.audio_format)
        f.addRow("Calidad:", quality_row)
        f.addRow(self.normalize_audio)

        # --- Video
        self.video_height = QComboBox()
        self.video_height.addItems([f"{h}p" for h in VIDEO_HEIGHTS])
        self.video_height.setCurrentIndex(VIDEO_HEIGHTS.index(settings.video_max_height))
        self.video_container = QComboBox()
        self.video_container.addItems([c.upper() for c in VIDEO_CONTAINERS])
        self.video_container.setCurrentIndex(VIDEO_CONTAINERS.index(settings.video_container))

        video_box = QGroupBox("Video")
        f = QFormLayout(video_box)
        f.addRow("Resolución máxima:", self.video_height)
        f.addRow("Contenedor:", self.video_container)

        # --- Extras
        self.embed_thumbnail = QCheckBox("Incrustar portada / miniatura")
        self.embed_thumbnail.setChecked(settings.embed_thumbnail)
        self.add_metadata = QCheckBox("Agregar metadatos (título, artista, álbum…)")
        self.add_metadata.setChecked(settings.add_metadata)
        self.square_cover = QCheckBox("Portada cuadrada en música (recorta el centro, sin perder calidad)")
        self.square_cover.setChecked(settings.square_cover)
        self.square_cover.setEnabled(settings.embed_thumbnail)
        self.embed_thumbnail.toggled.connect(self.square_cover.setEnabled)
        self.sponsorblock = QCheckBox("Quitar patrocinios y partes sin música (SponsorBlock)")
        self.sponsorblock.setToolTip(
            "Usa la base de datos comunitaria SponsorBlock (solo YouTube). Quita patrocinios, "
            "autopromoción y recordatorios de suscribirse; en música también las partes sin música.")
        self.sponsorblock.setChecked(settings.sponsorblock)
        extras_box = QGroupBox("Extras")
        v = QVBoxLayout(extras_box)
        v.addWidget(self.embed_thumbnail)
        v.addWidget(self.square_cover)
        v.addWidget(self.add_metadata)
        v.addWidget(self.sponsorblock)

        # --- Comportamiento
        self.check_updates = QCheckBox("Avisar cuando haya una versión nueva de yt-dlp")
        self.check_updates.setChecked(settings.check_updates)
        self.notifications = QCheckBox("Notificación del sistema al terminar (si la ventana no está al frente)")
        self.notifications.setChecked(settings.notifications)
        self.clipboard_watch = QCheckBox("Ofrecer pegar enlaces copiados al volver a la ventana")
        self.clipboard_watch.setChecked(settings.clipboard_watch)
        behavior_box = QGroupBox("Comportamiento")
        v = QVBoxLayout(behavior_box)
        v.addWidget(self.check_updates)
        v.addWidget(self.notifications)
        v.addWidget(self.clipboard_watch)

        # --- Carpetas
        self.music_dir = _PathPicker(settings.music_dir)
        self.video_dir = _PathPicker(settings.video_dir)
        dirs_box = QGroupBox("Carpetas de destino")
        f = QFormLayout(dirs_box)
        f.addRow("Música:", self.music_dir)
        f.addRow("Videos:", self.video_dir)

        # --- Avanzado
        self.js_runtime = QComboBox()
        for key in JS_RUNTIMES:
            self.js_runtime.addItem(_JS_LABELS[key], key)
        self.js_runtime.setCurrentIndex(JS_RUNTIMES.index(settings.js_runtime))
        self.ffmpeg = _PathPicker(settings.ffmpeg_location, pick_file=True,
                                  placeholder="Vacío = el incluido en la app o el del sistema")
        self.ffmpeg.edit.setToolTip("Puedes elegir el archivo ffmpeg o la carpeta que lo contiene.")
        test_btn = QPushButton("Probar")
        test_btn.clicked.connect(self._test_ffmpeg)
        self.ffmpeg.layout().addWidget(test_btn)
        self.ffmpeg_status = QLabel()
        self.ffmpeg_status.setWordWrap(True)
        self.ffmpeg.edit.editingFinished.connect(self._test_ffmpeg)
        self.ffmpeg.picked.connect(self._test_ffmpeg)
        adv_box = QGroupBox("Avanzado")
        f = QFormLayout(adv_box)
        f.addRow("Runtime de JavaScript:", self.js_runtime)
        f.addRow("FFmpeg:", self.ffmpeg)
        f.addRow("", self.ffmpeg_status)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        # Las opciones van dentro de un área con desplazamiento: en pantallas de poca
        # altura aparece una barra y los botones Guardar/Cancelar siguen visibles abajo.
        content = QWidget()
        content.setObjectName("settingsContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 8, 0)  # espacio para la barra
        for w in (audio_box, video_box, extras_box, behavior_box, dirs_box, adv_box):
            content_layout.addWidget(w)
        content_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)

        layout = QVBoxLayout(self)
        layout.addWidget(scroll, 1)
        layout.addWidget(buttons)

        # Tamaño inicial: el que necesita el contenido, sin pasar del 85 % del alto
        # de la pantalla. La ventana se puede agrandar o achicar libremente.
        hint = content.sizeHint()
        width, height = fit_size(max(560, hint.width() + 48),
                                 hint.height() + buttons.sizeHint().height() + 48,
                                 available_screen_size(self), max_w=0.95, max_h=0.85)
        self.resize(width, height)
        self.setMinimumHeight(min(320, height))
        self.setSizeGripEnabled(True)
        self._test_ffmpeg()  # muestra de entrada si FFmpeg funciona

    def _test_ffmpeg(self) -> None:
        """Prueba la ruta de FFmpeg y muestra el resultado debajo del campo."""
        from easytube.core.system_check import check_ffmpeg
        from easytube.gui import theme
        text = self.ffmpeg.value()
        ffmpeg, ffprobe = check_ffmpeg(text)
        origin = "" if text else " (incluido en la app o del sistema)"
        if ffmpeg.found and ffprobe.found:
            msg, color = f"✔ FFmpeg {ffmpeg.version}{origin}: listo para usarse.", theme.OK
        elif ffmpeg.found:
            msg, color = f"⚠ FFmpeg {ffmpeg.version} funciona, pero: {ffprobe.hint}", theme.WARNING
        else:
            msg, color = f"✖ {ffmpeg.hint}", theme.ERROR
        self.ffmpeg_status.setStyleSheet(f"color: {color};")
        self.ffmpeg_status.setText(msg)

    def _update_quality_label(self, value: int) -> None:
        text = {0: "0 (la mejor)", 10: "10 (la menor)"}.get(value, str(value))
        self.quality_label.setText(text)

    def result_settings(self) -> Settings:
        return replace(
            self._original,
            audio_format=AUDIO_FORMATS[self.audio_format.currentIndex()],
            audio_quality=self.audio_quality.value(),
            video_max_height=VIDEO_HEIGHTS[self.video_height.currentIndex()],
            video_container=VIDEO_CONTAINERS[self.video_container.currentIndex()],
            embed_thumbnail=self.embed_thumbnail.isChecked(),
            add_metadata=self.add_metadata.isChecked(),
            square_cover=self.square_cover.isChecked(),
            normalize_audio=self.normalize_audio.isChecked(),
            sponsorblock=self.sponsorblock.isChecked(),
            check_updates=self.check_updates.isChecked(),
            notifications=self.notifications.isChecked(),
            clipboard_watch=self.clipboard_watch.isChecked(),
            music_dir=self.music_dir.value() or self._original.music_dir,
            video_dir=self.video_dir.value() or self._original.video_dir,
            js_runtime=self.js_runtime.currentData(),
            ffmpeg_location=clean_path(self.ffmpeg.value()),  # sin comillas ni ~
        ).validated()
