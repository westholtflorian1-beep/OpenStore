"""OpenStore: a colorful, searchable Linux application marketplace."""
import glob
import os
import subprocess
from PySide6.QtCore import (Qt, QThread, Signal, QProcess, QSize, QSettings,
                           QPropertyAnimation, QEasingCurve)
from PySide6.QtGui import QIcon, QFont
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QTextEdit, QMessageBox,
    QComboBox, QFrame, QProgressBar, QDialog, QCheckBox, QDialogButtonBox,
    QMenu, QStyle,
)
from core.registry import ApplicationRegistry
from core.operations import install_command, remove_command, update_command, launch_command, download_command
from core.models import TrustLevel
from core.grouping import group_applications
from ui.cards import AppCard
from security.trust import assess_apt, assess_flatpak, assess_native, assess_remote_catalog, is_visible
from core.platform_info import distro_info, source_compatibility
from backends.remote_repos import arch_popularity, enrich_popularity, fedora_appstream, enrich_appstream_icons

CATEGORIES = ["All applications", "Popular picks", "Graphics", "Games", "Internet",
              "Development", "Multimedia", "Office", "Education", "Science",
              "Utilities", "System", "Settings", "Other"]
POPULAR = ["org.mozilla.firefox", "org.gimp.GIMP", "org.videolan.VLC",
           "org.blender.Blender", "org.kde.krita", "com.valvesoftware.Steam",
           "org.libreoffice.LibreOffice", "com.visualstudio.code",
           "org.prismlauncher.PrismLauncher", "org.audacityteam.Audacity"]

class SmoothListWidget(QListWidget):
    """A list with animated wheel scrolling instead of discrete jumps."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(1)
        self._scroll_animation = QPropertyAnimation(self.verticalScrollBar(), b"value", self)
        self._scroll_animation.setDuration(220)
        self._scroll_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._wheel_target = 0

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if not delta:
            super().wheelEvent(event)
            return
        bar = self.verticalScrollBar()
        if self._scroll_animation.state() == QPropertyAnimation.State.Running:
            start = self._wheel_target
            self._scroll_animation.stop()
        else:
            start = bar.value()
        # One traditional wheel notch moves about 90 pixels, smoothly.
        distance = delta / 120.0 * 90.0
        self._wheel_target = max(bar.minimum(), min(bar.maximum(), int(start - distance)))
        self._scroll_animation.setStartValue(bar.value())
        self._scroll_animation.setEndValue(self._wheel_target)
        self._scroll_animation.start()
        event.accept()


class CatalogWorker(QThread):
    finished_catalog = Signal(object, object)
    def __init__(self, enabled_sources, parent=None):
        super().__init__(parent)
        self.enabled_sources = enabled_sources

    def run(self):
        apps, errors = ApplicationRegistry(self.enabled_sources).discover()
        try:
            apps = enrich_appstream_icons(apps, fedora_appstream())
        except Exception as exc:
            errors.append(f"Application icon metadata unavailable: {exc}")
        apps = [app for app in apps
                if app.source != "Arch" or app.appstream_metadata]
        try:
            apps = enrich_popularity(apps, arch_popularity())
        except Exception as exc:
            errors.append(f"Popularity data unavailable: {exc}")
        self.finished_catalog.emit(apps, errors)

class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("OpenStore settings")
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)
        heading = QLabel("Catalog preferences")
        heading.setStyleSheet("font-size:20px;font-weight:800;color:#29335c;")
        layout.addWidget(heading)
        layout.addWidget(QLabel("Choose which software sources appear in the catalog."))
        self.apt = QCheckBox("APT packages (system repositories)")
        self.flatpak = QCheckBox("Flatpak applications (configured remotes)")
        self.dnf = QCheckBox("Fedora repository catalog (download packages)")
        self.pacman = QCheckBox("Arch Linux repository catalog (download packages)")
        self.untrusted = QCheckBox("Show applications from unrecognized sources")
        self.apt.setChecked(settings.get("show_apt", True))
        self.flatpak.setChecked(settings.get("show_flatpak", True))
        self.dnf.setChecked(settings.get("show_dnf", True))
        self.pacman.setChecked(settings.get("show_pacman", True))
        self.untrusted.setChecked(settings.get("show_untrusted", False))
        for widget in (self.apt, self.flatpak, self.dnf, self.pacman, self.untrusted):
            layout.addWidget(widget)
        note = QLabel("Unrecognized sources are not independently verified by OpenStore. Enabling them only makes their entries visible.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#68718a;")
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

class OpenStoreWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OpenStore")
        self.resize(1240, 820)
        self.apps, self.filtered, self.current = [], [], None
        self.filtered_groups = []
        self.worker = None
        self.process = None
        self.preferences = QSettings("OpenStore", "OpenStore")
        detected = distro_info()
        native = detected["native_source"]
        defaults = {
            "show_apt": native == "APT",
            "show_flatpak": True,
            "show_dnf": native == "DNF",
            "show_pacman": native == "Pacman",
            "show_untrusted": False,
        }
        # Apply distro-aware defaults only on first launch. Explicit user choices persist.
        self.settings = {
            key: self.preferences.value(key, default, type=bool)
            for key, default in defaults.items()
        }
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background:#f4f6fb; color:#18243a;
                font-family:'Inter','Noto Sans',sans-serif; font-size:13px;
            }
            QMainWindow { background:#f4f6fb; }
            QLabel#hero { font-size:31px; font-weight:850; color:#17243b; letter-spacing:-1px; }
            QLabel#sub { color:#718096; font-size:12px; }
            QLineEdit {
                background:#ffffff; border:1px solid #e2e8f2; border-radius:13px;
                padding:12px 15px; color:#1c2a42; selection-background-color:#536dfe;
            }
            QLineEdit:focus { border:1px solid #647cff; background:#ffffff; }
            QPushButton#sortButton {
                background:#ffffff; border:1px solid #e2e8f2; border-radius:13px;
                padding:12px 16px; color:#263653; font-weight:700; text-align:left;
            }
            QPushButton#sortButton:hover { border-color:#bdcaff; background:#f9faff; }
            QListWidget { background:transparent; border:0; outline:0; padding:5px 7px 5px 2px; }
            QListWidget::item { padding:10px 12px; border-radius:10px; color:#596a83; margin:2px 0; }
            QListWidget::item:hover { background:#e9eef8; color:#253650; }
            QListWidget::item:selected { background:#e4eaff; color:#4058d6; font-weight:800; }
            QListWidget#categories { padding:8px; background:#ffffff; border:1px solid #e7ecf4; border-radius:16px; }
            QListWidget#categories::item { padding:12px 13px; border-radius:9px; margin:2px 0; }
            QListWidget#categories::item:selected { background:#edf0ff; color:#4058d6; border-left:3px solid #536dfe; }
            QFrame#appCard {
                background:#ffffff; border:1px solid #e7ecf4; border-radius:18px;
            }
            QFrame#appCard:hover { border:1px solid #bdcaff; background:#fdfdff; }
            QFrame#appCard[selected="true"] { border:1px solid #7187ff; background:#f8f9ff; }
            QPushButton {
                background:#e9eef7; border:0; border-radius:10px; padding:9px 14px;
                color:#34445f; font-weight:700;
            }
            QPushButton:hover { background:#dce5f4; }
            QPushButton:pressed { background:#d1dcf0; }
            QPushButton#installButton { background:#536dfe; color:white; }
            QPushButton#installButton:hover { background:#4058e8; }
            QPushButton#runButton { background:#159b72; color:white; }
            QPushButton#runButton:hover { background:#0e805e; }
            QPushButton#removeButton { background:#e45468; color:white; }
            QPushButton#removeButton:hover { background:#cf3f55; }
            QPushButton#settingsButton {
                background:#e8edf6; color:#53647f; font-size:22px;
                border-radius:12px; padding:5px; min-width:38px; min-height:34px;
            }
            QPushButton#settingsButton:hover { background:#dce5f4; color:#3348aa; }
            QPushButton#providerButton { background:#f0f3fa; color:#53647f; border:1px solid #e3e9f3; border-radius:8px; padding:4px 9px; font-size:10px; font-weight:800; }
            QPushButton#providerButton:hover { background:#e5ebfa; color:#4058d6; border-color:#cbd6f6; }
            QPushButton:disabled { color:#a8b2c2; background:#edf0f5; }
            QTextEdit {
                background:#ffffff; border:1px solid #e2e8f2; border-radius:13px;
                padding:9px; color:#43536b; selection-background-color:#536dfe;
            }
            QProgressBar { background:#e4eaf4; border:0; border-radius:4px; height:6px; }
            QProgressBar::chunk { background:#536dfe; border-radius:4px; }
            QStatusBar { background:transparent; color:#718096; }
            QScrollBar:vertical {
                background:transparent; width:8px; margin:3px 1px 3px 1px; border:0;
            }
            QScrollBar::groove:vertical { background:transparent; border:0; }
            QScrollBar::handle:vertical {
                background:#c5cfdf; min-height:34px; border-radius:4px; border:0;
            }
            QScrollBar::handle:vertical:hover { background:#8296ba; }
            QScrollBar::handle:vertical:pressed { background:#536dfe; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height:0; background:transparent; border:0;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
            QScrollBar:horizontal { height:0; background:transparent; border:0; }
            QScrollBar::handle:horizontal { background:transparent; border:0; }
        """)
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(23, 19, 23, 15)
        outer.setSpacing(13)
        self.setCentralWidget(root)

        header = QHBoxLayout()
        brand = QVBoxLayout()
        title = QLabel("OpenStore")
        title.setObjectName("hero")
        subtitle = QLabel("Find your next favorite application.")
        subtitle.setObjectName("sub")
        brand.addWidget(title)
        brand.addWidget(subtitle)
        header.addLayout(brand)
        header.addStretch()
        detected = distro_info()
        self.system_label = QLabel(f"{detected['name']} · detecting software sources…")
        self.system_label.setObjectName("sub")
        self.system_label.setToolTip(
            f"Detected distribution: {detected['name']}\n"
            f"Native package manager: {detected['native_source'] or 'not identified'}"
        )
        header.addWidget(self.system_label, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(header)

        toolbar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search applications, descriptions or package IDs…")
        self.search.textChanged.connect(self.apply_filter)
        toolbar.addWidget(self.search, 1)
        self.sort_mode = 0
        self.sort_button = QPushButton("Sort: Popularity  ▾")
        self.sort_button.setObjectName("sortButton")
        self.sort_button.setMinimumWidth(190)
        self.sort_button.setToolTip("Uses opt-in Arch pkgstats usage percentages for matching package names; packages without a matching statistic are placed alphabetically after ranked apps.")
        self.sort_button.clicked.connect(self._show_sort_menu)
        toolbar.addWidget(self.sort_button)
        self.refresh_button = QPushButton("↻  Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        toolbar.addWidget(self.refresh_button)
        outer.addLayout(toolbar)

        body = QHBoxLayout()
        body.setSpacing(15)
        self.categories = SmoothListWidget()
        self.categories.addItems(CATEGORIES)
        self.categories.setObjectName("categories")
        self.categories.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.categories.verticalScrollBar().setSingleStep(12)
        self.categories.setFixedWidth(190)
        self.categories.currentRowChanged.connect(self.apply_filter)
        self.categories.setCurrentRow(0)
        body.addWidget(self.categories)

        content = QVBoxLayout()
        self.count_label = QLabel("Loading software catalogs…")
        self.count_label.setObjectName("sub")
        content.addWidget(self.count_label)
        self.cards = SmoothListWidget()
        self.cards.setSpacing(9)
        # Scroll by pixels rather than jumping between whole app-card rows.
        self.cards.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.cards.verticalScrollBar().setSingleStep(14)
        self.cards.setFrameShape(QFrame.Shape.NoFrame)
        self.cards.currentRowChanged.connect(self.card_selected)
        content.addWidget(self.cards, 1)
        self.load_more_button = QPushButton("Load 60 more applications")
        self.load_more_button.clicked.connect(self.load_more)
        self.load_more_button.hide()
        content.addWidget(self.load_more_button)
        body.addLayout(content, 1)
        outer.addLayout(body, 1)

        footer = QHBoxLayout()
        self.settings_button = QPushButton("⋯")
        self.settings_button.setObjectName("settingsButton")
        self.settings_button.setToolTip("OpenStore settings")
        self.settings_button.clicked.connect(self.open_settings)
        footer.addWidget(self.settings_button, 0, Qt.AlignmentFlag.AlignLeft)
        footer.addStretch()
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedWidth(130)
        self.progress.hide()
        footer.addWidget(self.progress)
        outer.addLayout(footer)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(66)
        self.log.setPlaceholderText("Download and package-manager activity appears here.")
        outer.addWidget(self.log)
        self.statusBar().showMessage("Ready")

    def _show_sort_menu(self):
        menu = QMenu(self)
        options = ["Popularity (Arch community reports)", "Name A–Z", "Name Z–A", "Installed first"]
        for index, label in enumerate(options):
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(index == self.sort_mode)
            action.triggered.connect(lambda checked=False, value=index, title=label:
                                     self._set_sort(value, title))
        menu.exec(self.sort_button.mapToGlobal(self.sort_button.rect().bottomLeft()))

    def _set_sort(self, index, label):
        self.sort_mode = index
        self.sort_button.setText(f"Sort: {label}  ▾")
        self.apply_filter()

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.settings.update(show_apt=dialog.apt.isChecked(),
                                 show_flatpak=dialog.flatpak.isChecked(),
                                 show_dnf=dialog.dnf.isChecked(),
                                 show_pacman=dialog.pacman.isChecked(),
                                 show_untrusted=dialog.untrusted.isChecked())
            for key, value in self.settings.items():
                self.preferences.setValue(key, value)
            self.apply_filter()

    def refresh(self):
        if self.worker and self.worker.isRunning():
            return
        self.refresh_button.setEnabled(False)
        self.statusBar().showMessage("Reading application catalogs…")
        self.progress.show()
        enabled_sources = set()
        if self.settings["show_apt"]:
            enabled_sources.add("APT")
        if self.settings["show_flatpak"]:
            enabled_sources.add("Flatpak")
        if self.settings["show_dnf"]:
            enabled_sources.add("DNF")
            if distro_info()["native_source"] != "DNF":
                enabled_sources.add("Fedora")
        if self.settings["show_pacman"]:
            enabled_sources.add("Pacman")
            if distro_info()["native_source"] != "Pacman":
                enabled_sources.add("Arch")
        self.worker = CatalogWorker(enabled_sources)
        self.worker.finished_catalog.connect(self.catalog_loaded)
        self.worker.start()

    def catalog_loaded(self, apps, errors):
        self.apps = apps
        self.refresh_button.setEnabled(True)
        self.progress.hide()
        groups = group_applications(apps)
        detected = distro_info()
        self.system_label.setText(
            f"{len(groups):,} applications · {detected['name']}"
        )
        self.apply_filter()
        note = f"Catalog loaded: {len(apps):,} application records."
        if errors:
            note += " Source warnings: " + " | ".join(errors)
        self.statusBar().showMessage(note, 15000)

    def _trust_visible(self, app):
        if app.source == "APT":
            assessment = assess_apt(app.package_id)
        elif app.source == "Flatpak":
            assessment = assess_flatpak(app.remote)
        elif app.source in {"Fedora", "Arch"}:
            assessment = assess_remote_catalog(app.source)
        else:
            assessment = assess_native(app.source)
        return is_visible(assessment.level, self.settings["show_untrusted"])

    def apply_filter(self, *_):
        if not hasattr(self, "cards"):
            return
        query = self.search.text().casefold().strip()
        category = self.categories.currentItem().text() if self.categories.currentItem() else "All applications"
        visible_apps = []
        for app in self.apps:
            if app.source == "APT" and not self.settings["show_apt"]:
                continue
            if app.source == "Flatpak" and not self.settings["show_flatpak"]:
                continue
            if app.source in {"DNF", "Fedora"} and not self.settings["show_dnf"]:
                continue
            if app.source in {"Pacman", "Arch"} and not self.settings["show_pacman"]:
                continue
            if not self._trust_visible(app):
                continue
            visible_apps.append(app)

        groups = group_applications(visible_apps)
        def matches_group(group):
            for app in group:
                if category == "Popular picks":
                    if app.popularity < 1.0 and app.package_id not in POPULAR and app.app_id not in POPULAR:
                        continue
                elif category != "All applications" and app.category != category:
                    continue
                haystack = f"{app.name} {app.package_id} {app.description} {app.source} {app.category} {app.remote}".casefold()
                if query and query not in haystack:
                    continue
                return True
            return False

        groups = [group for group in groups if matches_group(group)]
        mode = self.sort_mode
        def popularity(group):
            score = max((app.popularity for app in group), default=0.0)
            curated_rank = min(
                (POPULAR.index(candidate.package_id) if candidate.package_id in POPULAR else
                 POPULAR.index(candidate.app_id) if candidate.app_id in POPULAR else 999)
                for candidate in group
            )
            return (-score, curated_rank, group[0].name.casefold())
        if category == "Popular picks" or mode == 0:
            groups.sort(key=popularity)
        elif mode == 1:
            groups.sort(key=lambda group: group[0].name.casefold())
        elif mode == 2:
            groups.sort(key=lambda group: group[0].name.casefold(), reverse=True)
        else:
            groups.sort(key=lambda group: (not any(app.installed for app in group),
                                           group[0].name.casefold()))
        self.filtered_groups = groups
        self.filtered = [group[0] for group in groups]
        self.current = None
        self.cards.clear()
        self.displayed_count = 0
        self._append_cards(60)
        self._set_busy(self.process is not None and self.process.state() != QProcess.ProcessState.NotRunning)

    def _append_cards(self, amount=60):
        end = min(self.displayed_count + amount, len(self.filtered))
        for row in range(self.displayed_count, end):
            group = self.filtered_groups[row]
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 132))
            self.cards.addItem(item)
            card = AppCard(group)
            card.clicked.connect(self.card_action)
            card.provider_changed.connect(lambda app, index=row: self._provider_changed(index, app))
            self.cards.setItemWidget(item, card)
        self.displayed_count = end
        self.count_label.setText(f"Showing {end:,} of {len(self.filtered):,} applications")
        self.load_more_button.setVisible(end < len(self.filtered))

    def load_more(self):
        self._append_cards(60)

    def _provider_changed(self, row, app):
        if 0 <= row < len(self.filtered):
            self.filtered[row] = app
            if self.cards.currentRow() == row:
                self.current = app

    def card_selected(self, row):
        if row < 0 or row >= len(self.filtered):
            self.current = None
            return
        self.current = self.filtered[row]
        item = self.cards.item(row)
        widget = self.cards.itemWidget(item)
        if widget:
            widget.setProperty("selected", True)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def card_action(self, action_app):
        action, app = action_app
        self.current = app
        if action == "run":
            self.launch_selected()
        elif action == "remove":
            self.remove_selected()
        elif action == "download":
            self._run_operation("Download")
        else:
            self.install_selected()

    def _confirm(self, action):
        app = self.current
        if not app:
            return False
        text = (f"{action} {app.name}?\n\nPackage: {app.package_id}\nSource: {app.source}"
                f"\nVersion: {app.version or 'repository default'}\n\n"
                "The native package manager will handle dependencies and repository integrity checks.")
        return QMessageBox.question(self, f"Confirm {action.lower()}", text,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes

    def _run_operation(self, action):
        if not self.current:
            return
        if action == "Download":
            details = (f"Download {self.current.name} from {self.current.source}?\n\n"
                       f"Package: {self.current.package_filename}\nVersion: {self.current.version}\n\n"
                       "The package will be saved in ~/Downloads/OpenStore. OpenStore checks "
                       "its SHA-256 against the repository metadata when available. This "
                       "does not install the package or verify the repository signature.")
            answer = QMessageBox.question(self, "Download package", details,
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                        QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Yes:
                return
        if action == "Install":
            compatible, explanation = source_compatibility(self.current.source)
            if not compatible:
                answer = QMessageBox.warning(
                    self, "Installing from a different distribution",
                    f"{self.current.name} is offered by {self.current.source}, which is not "
                    f"the native provider for this system.\n\n{explanation}\n\n"
                    "OpenStore will still let you download and install it using that "
                    "provider if its repositories are configured. The package may not run "
                    "or may affect system stability. Continue anyway?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
        if action != "Download" and not self._confirm(action):
            return
        try:
            if action == "Download":
                program, args = download_command(self.current)
            elif action == "Install":
                program, args = install_command(self.current)
            elif action == "Remove":
                program, args = remove_command(self.current)
            else:
                program, args = update_command(self.current)
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot perform operation", str(exc))
            return
        self._start_process(program, args, action)

    def install_selected(self):
        self._run_operation("Install")

    def remove_selected(self):
        self._run_operation("Remove")

    def update_selected(self):
        self._run_operation("Update")

    def _set_busy(self, busy):
        self.refresh_button.setEnabled(not busy)
        for row in range(self.cards.count()):
            widget = self.cards.itemWidget(self.cards.item(row))
            if widget:
                for button in widget.findChildren(QPushButton):
                    button.setEnabled(not busy)

    def _start_process(self, program, args, action):
        self.log.clear()
        self.log.append(f"$ {program} " + " ".join(args))
        self.progress.show()
        self.process = QProcess(self)
        self.process.setProgram(program)
        self.process.setArguments(args)
        self.process.readyReadStandardOutput.connect(lambda: self._append_output(self.process.readAllStandardOutput().data().decode(errors="replace")))
        self.process.readyReadStandardError.connect(lambda: self._append_output(self.process.readAllStandardError().data().decode(errors="replace")))
        self.process.finished.connect(lambda code, status: self._operation_finished(action, code))
        self.process.errorOccurred.connect(lambda error: self._append_output(f"Process error: {error}"))
        self._set_busy(True)
        self.process.start()
        self.statusBar().showMessage(f"{action} in progress…")

    def _append_output(self, text):
        if text:
            self.log.moveCursor(self.log.textCursor().MoveOperation.End)
            self.log.insertPlainText(text)
            self.log.ensureCursorVisible()

    def _operation_finished(self, action, code):
        self.progress.hide()
        self._append_output(f"\nOpenStore: {action} finished with exit code {code}.\n")
        self.statusBar().showMessage(f"{action} {'completed' if code == 0 else 'failed'} (exit {code}).", 12000)
        self._set_busy(False)
        if code == 0:
            if action != "Download":
                self.refresh()
        else:
            QMessageBox.warning(self, f"{action} failed",
                                "The operation returned an error. See the operation log for details.")

    def launch_selected(self):
        if not self.current:
            return
        compatible, explanation = source_compatibility(self.current.source)
        if not compatible:
            answer = QMessageBox.warning(
                self, "Potentially incompatible application provider",
                f"You selected {self.current.name} from {self.current.source}.\n\n"
                f"{explanation}\n\n"
                "It may fail to start or behave incorrectly. OpenStore will still let "
                "you try, but cannot guarantee compatibility.\n\n"
                "Try to launch it anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            program, args = launch_command(self.current)
            result = subprocess.Popen([program, *args], stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, start_new_session=True)
            self.statusBar().showMessage(f"Started {self.current.name} (PID {result.pid}).", 6000)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Launch failed", str(exc))
