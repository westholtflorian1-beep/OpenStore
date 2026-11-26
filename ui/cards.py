"""Application cards with grouped package-provider selection."""
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QMenu, QStyle
from PySide6.QtGui import QIcon


class AppCard(QFrame):
    clicked = Signal(object)
    provider_changed = Signal(object)

    def __init__(self, providers, selected=False, parent=None):
        super().__init__(parent)
        self.providers = list(providers)
        self.installed_providers = [app for app in self.providers if app.installed]
        self.app = self.installed_providers[0] if self.installed_providers else self.providers[0]
        self.setObjectName("appCard")
        self.setProperty("selected", selected)
        self.setMinimumHeight(120)
        self.setMaximumHeight(136)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(19, 15, 19, 15)
        outer.setSpacing(18)

        icon = QLabel()
        icon.setFixedSize(72, 72)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet("background:#eef0ff;border-radius:18px;color:#6570c8;")
        qicon = self._application_icon(self.app)
        if not qicon.isNull():
            icon.setPixmap(qicon.pixmap(QSize(52, 52)))
        else:
            icon.setText((self.app.name[:1] or "?").upper())
            icon.setStyleSheet(icon.styleSheet() + "font-size:30px;font-weight:800;")
        outer.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)

        middle = QVBoxLayout()
        middle.setSpacing(5)
        name = QLabel(self.app.name)
        name.setStyleSheet("font-size:16px;font-weight:800;color:#26304e;")
        name.setWordWrap(False)
        middle.addWidget(name)
        description = QLabel(self.app.description or "No description supplied by the repository.")
        description.setStyleSheet("font-size:12px;color:#69738d;")
        description.setWordWrap(True)
        description.setMaximumHeight(34)
        middle.addWidget(description)
        middle.addStretch()
        outer.addLayout(middle, 1)

        right = QVBoxLayout()
        right.setSpacing(4)
        self.version_label = QLabel()
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.version_label.setStyleSheet("font-size:11px;color:#77809a;")
        right.addWidget(self.version_label)

        self.provider_button = QPushButton()
        self.provider_button.setObjectName("providerButton")
        self.provider_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.provider_button.setFixedHeight(27)
        self.provider_button.clicked.connect(self._show_provider_menu)
        right.addWidget(self.provider_button, 0, Qt.AlignmentFlag.AlignRight)
        right.addStretch()

        buttons = QHBoxLayout()
        buttons.setSpacing(7)
        self.run_button = QPushButton("Run")
        self.run_button.setObjectName("runButton")
        self.remove_button = QPushButton("Remove")
        self.remove_button.setObjectName("removeButton")
        self.install_button = QPushButton("Download" if self.app.download_url else "Install")
        self.install_button.setObjectName("installButton")
        for button in (self.run_button, self.remove_button, self.install_button):
            button.setFixedWidth(82 if button is not self.install_button else 171)
            button.setFixedHeight(31)
        self.run_button.clicked.connect(lambda: self.clicked.emit(("run", self.app)))
        self.remove_button.clicked.connect(lambda: self.clicked.emit(("remove", self.app)))
        self.install_button.clicked.connect(lambda: self.clicked.emit(("download" if self.app.download_url else "install", self.app)))
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.remove_button)
        buttons.addWidget(self.install_button)
        right.addLayout(buttons)
        outer.addLayout(right)
        self._update_provider_display()

    def _show_provider_menu(self):
        menu = QMenu(self)
        has_installed = bool(self.installed_providers)
        for app in self.providers:
            remote = f" · {app.remote}" if app.remote else ""
            status = "Installed" if app.installed else "Available"
            action = menu.addAction(f"{app.source}{remote}  —  {status}")
            action.setCheckable(True)
            action.setChecked(app is self.app)
            if has_installed and not app.installed:
                action.setEnabled(False)
                action.setToolTip("An equivalent application is already installed. Remove it first to switch providers.")
            action.triggered.connect(lambda checked=False, chosen=app: self._select_provider(chosen))
        menu.exec(self.provider_button.mapToGlobal(self.provider_button.rect().bottomLeft()))

    def _select_provider(self, app):
        if self.installed_providers and not app.installed:
            return
        self.app = app
        self._update_provider_display()
        self.provider_changed.emit(app)

    def _update_provider_display(self):
        self.version_label.setText(self.app.version or "Version not supplied")
        provider = self.app.source + (f" · {self.app.remote}" if self.app.remote else "")
        self.provider_button.setText(provider + "  ▾")
        self.provider_button.setToolTip("Choose package provider")
        if self.installed_providers:
            self.run_button.show()
            self.remove_button.show()
            self.install_button.hide()
            if len(self.installed_providers) > 1:
                self.provider_button.setToolTip("Choose which installed copy to run or remove")
        else:
            self.run_button.hide()
            self.remove_button.hide()
            self.install_button.setText("Download" if self.app.download_url else "Install")
            self.install_button.show()

    def _application_icon(self, app):
        import glob
        import os
        if app.icon_path and os.path.isfile(app.icon_path):
            icon = QIcon(app.icon_path)
            if not icon.isNull():
                return icon
        candidates = []
        if app.app_id:
            candidates.extend(glob.glob(f"/usr/share/applications/{app.app_id}*"))
            candidates.extend(glob.glob(f"/usr/local/share/applications/{app.app_id}*"))
            candidates.extend(glob.glob(os.path.expanduser(f"~/.local/share/applications/{app.app_id}*")))
        for path in candidates:
            if path.endswith(".desktop"):
                try:
                    from configparser import ConfigParser
                    parser = ConfigParser(interpolation=None, strict=False)
                    parser.read(path, encoding="utf-8")
                    icon_name = parser.get("Desktop Entry", "Icon", fallback="")
                    icon = QIcon(icon_name) if os.path.isabs(icon_name) else QIcon.fromTheme(icon_name)
                    if not icon.isNull():
                        return icon
                except Exception:
                    pass
        icon = QIcon.fromTheme(app.app_id)
        if not icon.isNull():
            return icon
        fallback = {
            "Games": QStyle.StandardPixmap.SP_MediaPlay,
            "Graphics": QStyle.StandardPixmap.SP_DesktopIcon,
            "Internet": QStyle.StandardPixmap.SP_DriveNetIcon,
            "Development": QStyle.StandardPixmap.SP_FileIcon,
            "Multimedia": QStyle.StandardPixmap.SP_MediaPlay,
            "Office": QStyle.StandardPixmap.SP_FileIcon,
            "Education": QStyle.StandardPixmap.SP_DirIcon,
            "Science": QStyle.StandardPixmap.SP_ComputerIcon,
            "System": QStyle.StandardPixmap.SP_ComputerIcon,
            "Settings": QStyle.StandardPixmap.SP_ComputerIcon,
            "Utilities": QStyle.StandardPixmap.SP_FileDialogContentsView,
        }
        return self.style().standardIcon(
            fallback.get(app.category, QStyle.StandardPixmap.SP_DesktopIcon)
        )
