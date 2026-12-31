from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QEvent, QProcess, QThread, QTimer, QUrl, Qt, Slot
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from easytube import APP_NAME, GITHUB_REPO, __version__
from easytube.core.app_updater import (
    AppRelease, appimage_path, can_install_automatically, download_asset, fetch_latest_release,
    install_kind, pick_asset,
)
from easytube.core.config import Settings, save_settings
from easytube.core import sync
from easytube.core.downloader import DownloadResult, Progress
from easytube.core.history import HistoryEntry, add_entry, now_iso
from easytube.core.info import MediaInfo, fetch_info, fetch_thumbnail, is_supported_url
from easytube.core.options import Mode, wants_square_cover
from easytube.core.queue import ItemStatus, QueueItem
from easytube.core.queue_store import load_queue, save_queue
from easytube.core.system_check import SystemStatus, get_system_status
from easytube.core.updater import UpdateInfo, can_self_update, check_for_update, update_command
from easytube.gui import theme
from easytube.gui.icon import app_icon
from easytube.gui.notifier import Notifier
from easytube.gui.process import start_detached
from easytube.gui.history_dialog import HistoryDialog
from easytube.gui.selection_dialog import SelectionDialog
from easytube.gui.settings_dialog import SettingsDialog
from easytube.gui.tasks import run_in_background
from easytube.gui.widgets import (
    InfoBar, PreviewCard, QueueItemWidget, SegmentedControl, _repolish,
)
from easytube.gui.sizing import available_screen_size, fit_size
from easytube.gui.worker import DownloadWorker, start_worker

PREVIEW_DELAY_MS = 450


def _looks_like_url(text: str) -> bool:
    return text.startswith(("http://", "https://")) and "." in text


def _urls_from_text(text: str) -> list[str]:
    """Saca los enlaces http(s) de un texto (uno por línea o separados por espacios)."""
    seen, urls = set(), []
    for part in (text or "").split():
        part = part.strip("<>\"'")
        if _looks_like_url(part) and part not in seen:
            seen.add(part)
            urls.append(part)
    return urls


def _is_mixed_url(url: str) -> bool:
    """Enlace de un video dentro de una playlist: el modo cambia lo que se descarga."""
    return "list=" in url and ("watch?v=" in url or "youtu.be/" in url)


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.system_status: SystemStatus | None = None

        # La cola de la sesión anterior se recupera; si quedaron pendientes,
        # la cola arranca en pausa para que la usuaria decida cuándo seguir.
        self.queue = load_queue()
        self._item_widgets: dict[int, QueueItemWidget] = {}
        self._worker: DownloadWorker | None = None
        self._thread: QThread | None = None
        self._active_id: int | None = None
        self._paused = self.queue.pending_count > 0
        self._run_done = 0  # resultados de la tanda actual (para la notificación final)
        self._run_errors = 0

        # Actualización de yt-dlp (versión con Python) y de EasyTube (versión empaquetada)
        self._update_process: QProcess | None = None
        self._after_current = None  # acción pendiente para cuando termine la descarga en curso
        self._app_release: AppRelease | None = None
        self._app_downloading = False
        self._installer_path: Path | None = None

        # Portapapeles: último texto ya revisado, para no ofrecer lo mismo dos veces
        self._clipboard_seen = ""

        # Vista previa
        self._preview_cache: dict[tuple[str, bool], tuple[MediaInfo, bytes | None]] = {}
        self._preview_seq = 0
        # Elementos elegidos de cada playlist: clave de vista previa -> índices
        self._selection: dict[tuple[str, bool], list[int]] = {}
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(PREVIEW_DELAY_MS)
        self._preview_timer.timeout.connect(self._start_preview)

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        # Tamaño inicial según la pantalla: 780×760 si cabe; en laptops pequeñas,
        # como máximo el 95 % del ancho y el 90 % del alto disponibles.
        width, height = fit_size(780, 760, available_screen_size(self))
        self.resize(width, height)
        self.setMinimumSize(min(560, width), min(460, height))
        self.setAcceptDrops(True)  # arrastrar y soltar enlaces sobre la ventana
        self._build_menu()
        self._build_ui()
        self.notifier = Notifier(self, app_icon())
        self._restore_queue_widgets()
        self._refresh_queue_header()

        QTimer.singleShot(0, self.refresh_system_status)
        if self.settings.check_updates:
            if can_self_update():
                QTimer.singleShot(1500, self.check_updates)  # pip: actualiza yt-dlp
            elif getattr(sys, "frozen", False):
                QTimer.singleShot(1500, self.check_app_update)  # empaquetada: versión nueva de EasyTube

    # ================================================================ interfaz
    def _build_menu(self) -> None:
        settings_action = QAction("Configuración…", self)
        settings_action.setShortcut(QKeySequence("Ctrl+,"))
        settings_action.triggered.connect(self.open_settings)
        music_action = QAction("Abrir carpeta de música", self)
        music_action.triggered.connect(lambda: self._open_folder(self.settings.music_dir))
        video_action = QAction("Abrir carpeta de videos", self)
        video_action.triggered.connect(lambda: self._open_folder(self.settings.video_dir))
        quit_action = QAction("Salir", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        update_action = QAction("Buscar actualizaciones", self)
        update_action.triggered.connect(lambda: self.check_updates(manual=True))
        system_action = QAction("Estado del sistema…", self)
        system_action.triggered.connect(self.show_system_status)
        about_action = QAction(f"Acerca de {APP_NAME}", self)
        about_action.triggered.connect(self.show_about)

        history_action = QAction("Historial de descargas…", self)
        history_action.setShortcut(QKeySequence("Ctrl+H"))
        history_action.triggered.connect(self.open_history)

        file_menu = self.menuBar().addMenu("&Archivo")
        file_menu.addAction(history_action)
        file_menu.addSeparator()
        file_menu.addActions([music_action, video_action])
        file_menu.addSeparator()
        file_menu.addAction(settings_action)
        file_menu.addSeparator()
        file_menu.addAction(quit_action)
        help_menu = self.menuBar().addMenu("A&yuda")
        help_menu.addActions([update_action, system_action, about_action])

    def _build_ui(self) -> None:
        # --- Encabezado
        title = QLabel(APP_NAME)
        title.setObjectName("appTitle")
        subtitle = QLabel("Descarga música y videos con yt-dlp")
        subtitle.setObjectName("appSubtitle")
        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        title_col.addWidget(title)
        title_col.addWidget(subtitle)

        settings_btn = QPushButton("⚙  Configuración")
        settings_btn.setObjectName("ghost")
        settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        settings_btn.clicked.connect(self.open_settings)

        header = QHBoxLayout()
        header.addLayout(title_col)
        header.addStretch(1)
        header.addWidget(settings_btn, alignment=Qt.AlignmentFlag.AlignTop)

        self.warning_banner = QLabel()
        self.warning_banner.setObjectName("banner")
        self.warning_banner.setWordWrap(True)
        self.warning_banner.hide()

        self.update_bar = InfoBar()  # versión nueva de yt-dlp
        self.clipboard_bar = InfoBar()  # enlace copiado

        # --- Tarjeta para agregar enlaces
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("Pega un enlace de YouTube, YouTube Music, etc.")
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.setAcceptDrops(False)
        self.url_edit.textChanged.connect(self._on_url_changed)
        self.url_edit.returnPressed.connect(self.add_to_queue)
        paste_btn = QPushButton("Pegar")
        paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        paste_btn.clicked.connect(self._paste)
        self.add_btn = QPushButton("＋  Agregar")
        self.add_btn.setObjectName("primary")
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self.add_to_queue)
        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(paste_btn)
        url_row.addWidget(self.add_btn)

        self.mode_selector = SegmentedControl()
        self.mode_selector.modeChanged.connect(self._on_mode_changed)
        self.input_status = QLabel(" ")
        self.input_status.setObjectName("muted")
        self.sync_check = QCheckBox("Solo lo nuevo")
        self.sync_check.setToolTip(
            "Sincronizar: si ya descargaste esta playlist antes, solo se bajan los elementos "
            "nuevos. Cada playlist lleva su propio registro.")
        self.sync_check.setChecked(self.settings.sync_playlists)
        self.sync_check.toggled.connect(self._on_sync_toggled)
        self.sync_check.setVisible(self.mode_selector.mode().is_playlist)

        mode_row = QHBoxLayout()
        mode_row.addWidget(self.mode_selector)
        mode_row.addSpacing(12)
        mode_row.addWidget(self.sync_check)
        mode_row.addSpacing(12)
        mode_row.addWidget(self.input_status, 1)

        input_card = QFrame()
        input_card.setObjectName("card")
        self.input_card = input_card
        card_layout = QVBoxLayout(input_card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(12)
        card_layout.addLayout(url_row)
        card_layout.addLayout(mode_row)

        # --- Vista previa
        self.preview = PreviewCard()
        self.preview.addRequested.connect(self.add_to_queue)
        self.preview.chooseRequested.connect(self.choose_items)
        self.preview.hide()

        # --- Cola
        queue_title = QLabel("Cola de descargas")
        queue_title.setObjectName("sectionTitle")
        self.queue_count = QLabel()
        self.queue_count.setObjectName("badge")
        self.clear_btn = QPushButton("Limpiar terminadas")
        self.clear_btn.setObjectName("ghost")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_finished)
        queue_header = QHBoxLayout()
        queue_header.addWidget(queue_title)
        queue_header.addWidget(self.queue_count)
        queue_header.addStretch(1)
        self.resume_btn = QPushButton("▶  Reanudar cola")
        self.resume_btn.setObjectName("primary")
        self.resume_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.resume_btn.clicked.connect(self.resume_queue)
        queue_header.addWidget(self.resume_btn)
        queue_header.addWidget(self.clear_btn)

        self.queue_container = QWidget()
        self.queue_container.setObjectName("queueContainer")
        self.queue_layout = QVBoxLayout(self.queue_container)
        self.queue_layout.setContentsMargins(0, 0, 4, 0)
        self.queue_layout.setSpacing(8)
        self.empty_label = QLabel("La cola está vacía.\nPega un enlace arriba para empezar.")
        self.empty_label.setObjectName("emptyState")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.queue_layout.addWidget(self.empty_label)
        self.queue_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.queue_container)
        scroll.viewport().setAutoFillBackground(False)

        # --- Registro
        self.log_toggle = QPushButton("▸  Mostrar registro")
        self.log_toggle.setObjectName("ghost")
        self.log_toggle.setCheckable(True)
        self.log_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.log_toggle.toggled.connect(self._toggle_log)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(3000)
        self.log_view.setFixedHeight(150)
        self.log_view.hide()

        root = QWidget()
        root.setObjectName("root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 16, 22, 14)
        layout.setSpacing(12)
        layout.addLayout(header)
        layout.addWidget(self.warning_banner)
        layout.addWidget(self.update_bar)
        layout.addWidget(self.clipboard_bar)
        layout.addWidget(input_card)
        layout.addWidget(self.preview)
        layout.addSpacing(4)
        layout.addLayout(queue_header)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.log_toggle, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.log_view)
        self.setCentralWidget(root)

    # ================================================================ ayudas
    def _set_input_status(self, text: str, kind: str = "info") -> None:
        self.input_status.setStyleSheet(f"color: {theme.STATUS_COLORS.get(kind, theme.MUTED)};")
        self.input_status.setText(text)

    def _paste(self) -> None:
        self.url_edit.setText(QGuiApplication.clipboard().text().strip())
        self.url_edit.setFocus()

    def _toggle_log(self, shown: bool) -> None:
        self.log_view.setVisible(shown)
        self.log_toggle.setText("▾  Ocultar registro" if shown else "▸  Mostrar registro")

    def _open_folder(self, path: str) -> None:
        folder = Path(path).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _refresh_queue_header(self) -> None:
        total = len(self.queue)
        pending = self.queue.pending_count
        active = 1 if self.queue.active() else 0
        if total == 0:
            self.queue_count.setText("vacía")
        elif pending or active:
            self.queue_count.setText(f"{pending + active} por descargar · {total} en total")
        else:
            self.queue_count.setText(f"{total} terminadas")
        if self._paused and pending:
            self.queue_count.setText(f"en pausa · {pending} por descargar")
        self.empty_label.setVisible(total == 0)
        self.clear_btn.setEnabled(any(i.status.finished for i in self.queue.items))
        self.resume_btn.setVisible(self._paused and pending > 0)

    # ================================================================ vista previa
    def _preview_key(self, url: str, mode: Mode) -> tuple[str, bool]:
        # Solo importa si se pide la playlist completa o un solo elemento
        return (url, mode.is_playlist)

    def _on_url_changed(self, text: str) -> None:
        self._set_input_status(" ")
        if _looks_like_url(text.strip()):
            self._preview_timer.start()
        else:
            self._preview_timer.stop()
            self._preview_seq += 1  # descarta respuestas pendientes
            self.preview.hide()

    def _on_mode_changed(self, mode: Mode) -> None:
        self.preview.set_square(wants_square_cover(self.settings, mode))
        self.sync_check.setVisible(mode.is_playlist)
        self._refresh_choose()
        url = self.url_edit.text().strip()
        if _looks_like_url(url) and _is_mixed_url(url):
            self._start_preview()

    def _start_preview(self) -> None:
        url = self.url_edit.text().strip()
        if not _looks_like_url(url):
            return
        mode = self.mode_selector.mode()
        key = self._preview_key(url, mode)
        if key in self._preview_cache:
            self._show_preview(*self._preview_cache[key])
            return

        self._preview_seq += 1
        self.preview.set_square(wants_square_cover(self.settings, mode))
        self.preview.show_loading()
        settings = self.settings

        def job():
            info = fetch_info(url, settings, mode)
            return key, info, fetch_thumbnail(info.thumbnail_url)

        run_in_background(self._preview_seq, job, self._on_preview_done, self._on_preview_failed)

    @Slot(object, object)
    def _on_preview_done(self, seq: int, result) -> None:
        key, info, thumb = result
        self._preview_cache[key] = (info, thumb)
        self._update_queued_items_from_preview(key, info, thumb)
        if seq == self._preview_seq:
            self._show_preview(info, thumb)

    @Slot(object, str)
    def _on_preview_failed(self, seq: int, message: str) -> None:
        if seq == self._preview_seq:
            self.preview.show_error(message)

    def _show_preview(self, info: MediaInfo, thumb: bytes | None) -> None:
        self.preview.set_square(wants_square_cover(self.settings, self.mode_selector.mode()))
        self.preview.show_info(info, thumb)
        url = self.url_edit.text().strip()
        # Enlace de playlist pura en un modo individual: pasamos al modo de playlist
        # equivalente (Canción -> Álbum / playlist, Video -> Playlist de videos)
        mode = self.mode_selector.mode()
        if info.is_playlist and not mode.is_playlist and not _is_mixed_url(url):
            self.mode_selector.set_mode(mode.as_playlist())
            self._set_input_status(f"Detectamos una playlist: modo cambiado a {mode.as_playlist().label}.")
        self._refresh_choose()

    # ================================================================ elegir elementos
    def _current_playlist_info(self) -> tuple[tuple[str, bool], MediaInfo] | None:
        url = self.url_edit.text().strip()
        mode = self.mode_selector.mode()
        key = self._preview_key(url, mode)
        cached = self._preview_cache.get(key)
        if not (mode.is_playlist and cached and cached[0].is_playlist and cached[0].entries):
            return None
        return key, cached[0]

    def _refresh_choose(self) -> None:
        current = self._current_playlist_info()
        if current is None:
            self.preview.set_choose_available(False)
            return
        key, info = current
        chosen = self._selection.get(key)
        text = f"Se descargarán {len(chosen)} de {len(info.entries)}" if chosen else ""
        self.preview.set_choose_available(True, text)

    def choose_items(self) -> None:
        current = self._current_playlist_info()
        if current is None:
            return
        key, info = current
        chosen = self._selection.get(key)
        dialog = SelectionDialog(info.title, info.entries, set(chosen) if chosen else None, self)
        if dialog.exec():
            picked = dialog.selected_indexes()
            if len(picked) == len(info.entries):
                self._selection.pop(key, None)  # todos = sin selección
            else:
                self._selection[key] = picked
            self._refresh_choose()

    def _on_sync_toggled(self, checked: bool) -> None:
        self.settings.sync_playlists = checked  # se recuerda para la próxima vez
        save_settings(self.settings)

    def _update_queued_items_from_preview(self, key: tuple[str, bool], info: MediaInfo,
                                          thumb: bytes | None) -> None:
        """Si se agregó a la cola antes de que llegara la vista previa, la completa."""
        for item in self.queue.items:
            if self._preview_key(item.url, item.mode) == key and item.title == item.url:
                item.title = info.title
                item.subtitle = info.subtitle
                item.thumbnail = thumb
                self._item_widgets[item.id].update_from(item)

    # ================================================================ cola
    def add_to_queue(self) -> None:
        url = self.url_edit.text().strip()
        if not url:
            self._set_input_status("Pega un enlace primero.", "warning")
            self.url_edit.setFocus()
            return
        mode = self.mode_selector.mode()
        if self.queue.is_queued(url, mode):
            self._set_input_status("Ese enlace ya está en la cola.", "warning")
            return
        self._enqueue(url, mode)
        self.url_edit.clear()
        self.preview.hide()
        self._set_input_status("Agregado a la cola.", "ok")
        self._start_queue()

    def _enqueue(self, url: str, mode: Mode) -> QueueItem:
        key = self._preview_key(url, mode)
        cached = self._preview_cache.get(key)
        item = QueueItem(url, mode, sync=mode.is_playlist and self.sync_check.isChecked())
        if cached:
            info, thumb = cached
            item.title, item.subtitle, item.thumbnail = info.title, info.subtitle, thumb
        chosen = self._selection.pop(key, None) if mode.is_playlist else None
        if chosen:
            item.playlist_items = sync.indexes_to_spec(chosen)
            total = len(cached[0].entries) if cached else 0
            uploader = cached[0].uploader if cached else ""
            item.subtitle = "  ·  ".join(filter(None, [uploader, f"{len(chosen)} de {total} elementos"]))
        if item.sync:
            item.subtitle = "  ·  ".join(filter(None, [item.subtitle, "solo lo nuevo"]))
        self.queue.add(item)
        self._add_item_widget(item)
        return item

    def _add_item_widget(self, item: QueueItem) -> None:
        widget = QueueItemWidget(item, square_thumb=wants_square_cover(self.settings, item.mode))
        widget.cancelRequested.connect(self.cancel_item)
        widget.removeRequested.connect(self.remove_item)
        widget.retryRequested.connect(self.retry_item)
        widget.openRequested.connect(self.open_item_folder)
        self._item_widgets[item.id] = widget
        self.queue_layout.insertWidget(self.queue_layout.count() - 1, widget)  # antes del stretch

    def _restore_queue_widgets(self) -> None:
        for item in self.queue.items:
            self._add_item_widget(item)
        if self._paused:
            n = self.queue.pending_count
            self._set_input_status(
                f"Se recuperaron {n} descarga(s) pendiente(s) de la sesión anterior. "
                "Pulsa «Reanudar cola» para continuar.", "warning")

    def _persist(self) -> None:
        try:
            save_queue(self.queue)
        except OSError as exc:
            self._on_log("warning", f"No se pudo guardar la cola: {exc}")

    def _start_queue(self) -> None:
        """Agregar algo nuevo reanuda la cola (empieza por lo más antiguo)."""
        self._paused = False
        self._persist()
        self._refresh_queue_header()
        self._process_next()

    def resume_queue(self) -> None:
        self._set_input_status(" ")
        self._start_queue()

    def _process_next(self) -> None:
        if self._worker is not None or self._paused:
            self._refresh_queue_header()
            return
        item = self.queue.next_pending()
        if item is None:
            self._refresh_queue_header()
            return

        item.status = ItemStatus.DOWNLOADING
        item.message = ""
        self._active_id = item.id
        self._item_widgets[item.id].update_from(item)
        self._refresh_queue_header()
        self._persist()
        self.log_view.appendPlainText(f"\n━━ {item.title}")

        # Se usa la configuración vigente al momento de empezar este elemento
        archive = str(sync.archive_path(item.url, item.mode)) if item.sync and item.mode.is_playlist else None
        self._worker = DownloadWorker(item.url, self.settings, item.mode,
                                      playlist_items=item.playlist_items, archive=archive)
        self._worker.progress.connect(self._on_progress)
        self._worker.log.connect(self._on_log)
        self._worker.finished.connect(self._on_finished)
        self._thread = start_worker(self._worker, self)

    @Slot(object)
    def _on_progress(self, p: Progress) -> None:
        item = self.queue.get(self._active_id) if self._active_id else None
        if item is None:
            return
        # Si no había vista previa, el título real llega con el progreso
        if not item.mode.is_playlist and p.title and item.title == item.url:
            item.title = p.title
            self._item_widgets[item.id].title.set_full_text(p.title)
        self._item_widgets[item.id].set_progress(p)

    @Slot(str, str)
    def _on_log(self, level: str, msg: str) -> None:
        prefix = {"warning": "⚠ ", "error": "✖ "}.get(level, "")
        self.log_view.appendPlainText(prefix + msg)

    @Slot(object)
    def _on_finished(self, result: DownloadResult) -> None:
        item = self.queue.get(self._active_id) if self._active_id else None
        self._worker = None
        self._thread = None
        self._active_id = None

        if item is not None:
            item.files = result.files
            item.message = result.message
            if result.cancelled:
                item.status = ItemStatus.CANCELLED
            elif result.success:
                item.status = ItemStatus.DONE
            else:
                item.status = ItemStatus.ERROR
            self._item_widgets[item.id].update_from(item)
            self._notify_result(item)
            self._record_history(item)

        self._persist()
        self._refresh_queue_header()
        if self._after_current is not None:
            action, self._after_current = self._after_current, None
            action()
            return
        QTimer.singleShot(0, self._process_next)

    @Slot(int)
    def cancel_item(self, item_id: int) -> None:
        if item_id == self._active_id and self._worker:
            self._worker.cancel()
            self._item_widgets[item_id].set_status(
                "Cancelando… (si está convirtiendo, termina ese paso primero)", "warning")

    @Slot(int)
    def remove_item(self, item_id: int) -> None:
        if self.queue.remove(item_id):
            widget = self._item_widgets.pop(item_id)
            widget.deleteLater()
            self._persist()
            self._refresh_queue_header()

    @Slot(int)
    def retry_item(self, item_id: int) -> None:
        if self.queue.retry(item_id):
            self._item_widgets[item_id].update_from(self.queue.get(item_id))
            self._start_queue()

    @Slot(int)
    def open_item_folder(self, item_id: int) -> None:
        item = self.queue.get(item_id)
        if item and item.files:
            self._open_folder(str(Path(item.files[-1]).parent))

    def clear_finished(self) -> None:
        for item_id in self.queue.clear_finished():
            self._item_widgets.pop(item_id).deleteLater()
        self._persist()
        self._refresh_queue_header()

    # ================================================================ sistema
    def refresh_system_status(self) -> None:
        self.system_status = get_system_status(self.settings.ffmpeg_location)
        problems = []
        ffmpeg = self.system_status.get("FFmpeg")
        ffprobe = self.system_status.get("ffprobe")
        if not (ffmpeg and ffmpeg.found):
            reason = ffmpeg.hint if ffmpeg else ""
            problems.append(f"FFmpeg no está disponible. {reason}".strip())
        elif ffprobe and not ffprobe.found:
            problems.append(ffprobe.hint or "Falta ffprobe (viene junto con FFmpeg).")
        if not self.system_status.js_runtime_ok:
            problems.append("No se encontró Deno ni Node.js: YouTube puede fallar o dar "
                            "menos formatos. Reinstala con: pip install -e .")
        self.warning_banner.setText("\n".join(problems))
        self.warning_banner.setVisible(bool(problems))

    def show_system_status(self) -> None:
        self.refresh_system_status()
        lines = []
        for tool in self.system_status.tools:
            mark = "✅" if tool.found else "❌"
            info = tool.version or ("" if tool.found else tool.hint)
            lines.append(f"{mark}  <b>{tool.name}</b>  {info}")
        QMessageBox.information(self, "Estado del sistema", "<br>".join(lines))

    def show_about(self) -> None:
        QMessageBox.about(
            self, f"Acerca de {APP_NAME}",
            f"<b>{APP_NAME} {__version__}</b><br>Interfaz gráfica para yt-dlp.<br><br>"
            "Usa esta herramienta respetando los términos de servicio de cada "
            "plataforma y las leyes de tu país.")

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec():
            self.settings = dialog.result_settings()
            save_settings(self.settings)
            self._preview_cache.clear()  # el runtime de JS pudo cambiar
            self.preview.set_square(wants_square_cover(self.settings, self.mode_selector.mode()))
            self.refresh_system_status()
            self._set_input_status("Configuración guardada. Aplica a las próximas descargas.", "ok")

    def closeEvent(self, event) -> None:
        if self._update_process is not None or self._app_downloading:
            QMessageBox.information(self, "Actualizando", "Espera a que termine la actualización.")
            event.ignore()
            return
        if self._worker is not None:
            answer = QMessageBox.question(
                self, "Descarga en curso",
                "Hay una descarga en curso. ¿Salir de todos modos?\n\n"
                "La cola se guardará y al volver a abrir EasyTube podrás reanudarla; "
                "la descarga interrumpida continuará desde donde se quedó.")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._worker.cancel()
            if self._thread:
                self._thread.quit()
                self._thread.wait(5000)
        self._persist()  # lo que se estaba descargando se guarda como "En espera"
        self.notifier.hide()
        event.accept()

    # ================================================================ historial
    def _record_history(self, item: QueueItem) -> None:
        if item.status not in (ItemStatus.DONE, ItemStatus.ERROR):
            return  # lo cancelado no se anota
        if item.status is ItemStatus.DONE and not item.files:
            return  # sincronización sin nada nuevo: no hay nada que anotar
        title = item.title
        if title == item.url and item.files:
            # Sin vista previa: el nombre del archivo (o de la carpeta, si es playlist)
            first = Path(item.files[0])
            title = first.parent.name if item.mode.is_playlist else first.stem
        try:
            add_entry(HistoryEntry(date=now_iso(), title=title, url=item.url,
                                   mode=item.mode.value, status=item.status.value,
                                   message=item.message, files=list(item.files)))
        except OSError as exc:
            self._on_log("warning", f"No se pudo guardar el historial: {exc}")

    def open_history(self) -> None:
        dialog = HistoryDialog(self)
        dialog.redownloadRequested.connect(self._redownload_from_history)
        dialog.exec()

    def _redownload_from_history(self, url: str, mode_value: str) -> None:
        try:
            mode = Mode(mode_value)
        except ValueError:
            mode = self.mode_selector.mode()
        if self.queue.is_queued(url, mode):
            self._set_input_status("Ese enlace ya está en la cola.", "warning")
            return
        self._enqueue(url, mode)
        self._set_input_status(f"Agregado a la cola desde el historial como «{mode.label}».", "ok")
        self._start_queue()

    # ================================================================ notificaciones
    def _notify_result(self, item: QueueItem) -> None:
        if item.status is ItemStatus.CANCELLED:
            return
        self._run_done += 1
        self._run_errors += item.status is ItemStatus.ERROR
        queue_idle = self.queue.next_pending() is None
        if self.settings.notifications and not self.isActiveWindow():
            if queue_idle and self._run_done > 1:
                ok = self._run_done - self._run_errors
                body = f"{ok} descarga(s) completada(s)"
                if self._run_errors:
                    body += f", {self._run_errors} con error"
                self.notifier.notify("Cola terminada", body, error=bool(self._run_errors))
            elif item.status is ItemStatus.DONE:
                self.notifier.notify("Descarga completada", item.title)
            else:
                self.notifier.notify("Error en la descarga", f"{item.title}\n{item.message}", error=True)
        if queue_idle:
            self._run_done = self._run_errors = 0

    # ================================================================ arrastrar y soltar
    def _urls_from_mime(self, mime) -> list[str]:
        urls = [u.toString() for u in mime.urls() if u.scheme() in ("http", "https")] if mime.hasUrls() else []
        if not urls and mime.hasText():
            urls = _urls_from_text(mime.text())
        return urls

    def _set_drop_highlight(self, on: bool) -> None:
        self.input_card.setProperty("drop", "true" if on else "false")
        _repolish(self.input_card)

    def dragEnterEvent(self, event) -> None:
        if self._urls_from_mime(event.mimeData()):
            event.acceptProposedAction()
            self._set_drop_highlight(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self._set_drop_highlight(False)

    def dropEvent(self, event) -> None:
        self._set_drop_highlight(False)
        urls = self._urls_from_mime(event.mimeData())
        if not urls:
            return
        event.acceptProposedAction()
        if len(urls) == 1:
            # Un enlace: va al campo y aparece la vista previa, igual que al pegar
            self.url_edit.setText(urls[0])
            self.url_edit.setFocus()
            return
        # Varios enlaces: se agregan directo a la cola con el modo seleccionado
        mode = self.mode_selector.mode()
        added = [u for u in urls if not self.queue.is_queued(u, mode)]
        for url in added:
            self._enqueue(url, mode)
        self._set_input_status(f"{len(added)} enlace(s) agregados a la cola como «{mode.label}».", "ok")
        if added:
            self._start_queue()

    # ================================================================ portapapeles
    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            QTimer.singleShot(150, self._check_clipboard)

    def _check_clipboard(self) -> None:
        if not self.settings.clipboard_watch or self.url_edit.text().strip():
            return
        text = QGuiApplication.clipboard().text().strip()
        if not text or text == self._clipboard_seen:
            return
        self._clipboard_seen = text  # se ofrece una sola vez por cada texto copiado
        if any(i.url == text for i in self.queue.items):
            return
        # La revisión contra los extractores de yt-dlp va en segundo plano
        run_in_background(text, lambda: is_supported_url(text),
                          self._on_clipboard_checked, self._on_background_failed)

    @Slot(object, object)
    def _on_clipboard_checked(self, text: str, supported: bool) -> None:
        if not supported or self.url_edit.text().strip():
            return
        short = text if len(text) <= 70 else text[:67] + "…"
        self.clipboard_bar.show_message(
            f"Copiaste un enlace: <b>{short}</b>", [("Pegar", lambda: self._use_clipboard(text))])

    def _use_clipboard(self, text: str) -> None:
        self.clipboard_bar.hide()
        self.url_edit.setText(text)
        self.url_edit.setFocus()

    @Slot(object, str)
    def _on_background_failed(self, _tag, message: str) -> None:
        self._on_log("warning", message)

    # ================================================================ actualización de yt-dlp
    def check_updates(self, manual: bool = False) -> None:
        if not can_self_update():
            # Versión empaquetada: yt-dlp viene adentro, se actualiza toda la app
            self.check_app_update(manual)
            return
        run_in_background(manual, check_for_update, self._on_update_checked, self._on_update_check_failed)

    @Slot(object, object)
    def _on_update_checked(self, manual: bool, info: UpdateInfo) -> None:
        if info.available:
            self.update_bar.show_message(
                f"Hay una versión nueva de yt-dlp: <b>{info.installed}</b> → <b>{info.latest}</b>. "
                "Actualizar ayuda cuando YouTube cambia algo y las descargas fallan.",
                [("Actualizar", self.start_update)])
        elif manual:
            QMessageBox.information(self, "Actualizaciones",
                                    f"yt-dlp está al día (versión {info.installed}).")

    @Slot(object, str)
    def _on_update_check_failed(self, manual: bool, message: str) -> None:
        self._on_log("warning", f"No se pudo buscar actualizaciones: {message}")
        if manual:
            QMessageBox.warning(self, "Actualizaciones",
                                f"No se pudo consultar la versión más reciente.\n\n{message}")

    def start_update(self) -> None:
        if self._update_process is not None:
            return
        if self._worker is not None:
            # No se actualiza a media descarga: se pausa la cola y se espera
            self._paused = True
            self._after_current = self.start_update
            self._refresh_queue_header()
            self.update_bar.show_message(
                "La actualización empezará cuando termine la descarga en curso…")
            return

        self._paused = True
        self._refresh_queue_header()
        self.update_bar.show_message("Actualizando yt-dlp… (el detalle aparece en el registro)")
        if not self.log_toggle.isChecked():
            self.log_toggle.setChecked(True)
        self.log_view.appendPlainText("\n━━ Actualizando yt-dlp")

        program, args = update_command()
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(self._on_update_output)
        proc.finished.connect(self._on_update_finished)
        proc.errorOccurred.connect(self._on_update_error)
        self._update_process = proc
        proc.start(program, args)

    def _on_update_output(self) -> None:
        if self._update_process:
            data = self._update_process.readAllStandardOutput().data()
            text = data.decode("utf-8", errors="replace").rstrip()
            if text:
                self.log_view.appendPlainText(text)

    def _on_update_finished(self, exit_code: int, _status=None) -> None:
        self._update_process = None
        if exit_code == 0:
            self.update_bar.show_message(
                "yt-dlp se actualizó. Reinicia EasyTube para usar la versión nueva "
                "(la cola se conserva).", [("Reiniciar ahora", self.restart_app)], kind="ok")
        else:
            self.update_bar.show_message(
                "No se pudo actualizar yt-dlp. Revisa el registro para ver el detalle.",
                [("Reintentar", self.start_update)], kind="error")
            self._paused = False
            self._process_next()
        self._refresh_queue_header()

    def _on_update_error(self, _error) -> None:
        if self._update_process and self._update_process.state() == QProcess.ProcessState.NotRunning:
            self._on_update_finished(-1)

    # ================================================================ actualización de EasyTube
    def check_app_update(self, manual: bool = False) -> None:
        run_in_background(manual, fetch_latest_release, self._on_app_release, self._on_app_release_failed)

    @Slot(object, object)
    def _on_app_release(self, manual: bool, release: AppRelease) -> None:
        if not release.is_newer_than(__version__):
            if manual:
                QMessageBox.information(self, "Actualizaciones",
                                        f"EasyTube está al día (versión {__version__}).")
            return
        self._app_release = release
        kind = install_kind()
        asset = pick_asset(release, kind)
        text = (f"Hay una versión nueva de EasyTube: <b>{__version__}</b> → <b>{release.version}</b>. "
                "Trae el yt-dlp más reciente, que ayuda cuando YouTube cambia algo.")
        if asset and can_install_automatically(kind):
            size = f" ({asset.size >> 20} MB)" if asset.size else ""
            self.update_bar.show_message(text, [(f"Actualizar{size}", self.start_app_update),
                                                ("Novedades", self._open_release_page)])
        else:
            # Versión portable: se descarga a mano desde la página
            self.update_bar.show_message(text, [("Descargar", self._open_release_page)])

    @Slot(object, str)
    def _on_app_release_failed(self, manual: bool, message: str) -> None:
        self._on_log("warning", f"No se pudo buscar actualizaciones de EasyTube: {message}")
        if manual:
            QMessageBox.warning(self, "Actualizaciones",
                                f"No se pudo consultar la versión más reciente.\n\n{message}")

    def _open_release_page(self) -> None:
        url = (self._app_release.page_url if self._app_release
               else f"https://github.com/{GITHUB_REPO}/releases/latest")
        QDesktopServices.openUrl(QUrl(url))

    def start_app_update(self) -> None:
        release = self._app_release
        if release is None or self._app_downloading:
            return
        kind = install_kind()
        asset = pick_asset(release, kind)
        if asset is None or not can_install_automatically(kind):
            self._open_release_page()
            return
        if self._worker is not None:
            self._paused = True
            self._after_current = self.start_app_update
            self._refresh_queue_header()
            self.update_bar.show_message(
                "La actualización empezará cuando termine la descarga en curso…")
            return

        self._paused = True
        self._app_downloading = True
        self._refresh_queue_header()
        # AppImage: se reemplaza el mismo archivo (los accesos directos siguen sirviendo).
        # Windows: el instalador nuevo se guarda en la carpeta temporal.
        dest = appimage_path() if kind == "appimage" else Path(tempfile.gettempdir()) / asset.name
        size = f" ({asset.size >> 20} MB)" if asset.size else ""
        self.update_bar.show_message(
            f"Descargando EasyTube {release.version}{size}… puede tardar unos minutos.")
        run_in_background(kind, lambda: download_asset(asset, dest),
                          self._on_app_downloaded, self._on_app_download_failed)

    @Slot(object, object)
    def _on_app_downloaded(self, kind: str, path: Path) -> None:
        self._app_downloading = False
        version = self._app_release.version if self._app_release else ""
        if kind == "appimage":
            self.update_bar.show_message(
                f"EasyTube {version} quedó instalado. Reinicia para usarlo (la cola se conserva).",
                [("Reiniciar ahora", self.restart_app)], kind="ok")
        else:
            self._installer_path = path
            self.update_bar.show_message(
                f"Se descargó el instalador de EasyTube {version}. Al instalar, EasyTube se "
                "cerrará y la cola se conservará.", [("Instalar ahora", self._run_installer)], kind="ok")

    @Slot(object, str)
    def _on_app_download_failed(self, _kind: str, message: str) -> None:
        self._app_downloading = False
        self._on_log("error", message)
        self.update_bar.show_message(
            f"No se pudo actualizar EasyTube: {message}",
            [("Reintentar", self.start_app_update), ("Abrir página", self._open_release_page)],
            kind="error")
        self._paused = False
        self._process_next()

    def _run_installer(self) -> None:
        if not self._installer_path:
            return
        self._persist()
        start_detached(str(self._installer_path), [])
        self.close()

    def restart_app(self) -> None:
        self._persist()
        appimage = appimage_path()
        if appimage is not None:
            # Dentro de un AppImage, sys.executable apunta a una carpeta temporal que
            # desaparece al cerrar: hay que volver a abrir el archivo .AppImage
            start_detached(str(appimage), [])
        elif getattr(sys, "frozen", False):
            start_detached(sys.executable, [])  # el propio EasyTube.exe
        else:
            # Mismo Python que ahora (pythonw en Windows: sin consola)
            start_detached(sys.executable, ["-m", "easytube"])
        self.close()
