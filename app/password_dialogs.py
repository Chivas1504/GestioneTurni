from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.auth import create_password_record, validate_new_password, verify_password
from app.resources import app_icon
from app.styles import DIALOG_STYLE


class ChangePasswordDialog(QDialog):
    def __init__(self, *, current_config: dict[str, Any], parent=None) -> None:
        super().__init__(parent)

        self.current_config = current_config
        self.password_record: dict[str, object] | None = None

        self.setWindowTitle("Cambia password")
        self.setWindowIcon(app_icon())
        self.setModal(True)
        self.setFixedSize(500, 390)

        title = QLabel("CAMBIA PASSWORD")
        title.setObjectName("passwordTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.current_password_input = QLineEdit()
        self.current_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.current_password_input.setMaxLength(128)
        self.current_password_input.setMinimumHeight(44)

        self.new_password_input = QLineEdit()
        self.new_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_password_input.setMaxLength(128)
        self.new_password_input.setMinimumHeight(44)

        self.confirm_password_input = QLineEdit()
        self.confirm_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_password_input.setMaxLength(128)
        self.confirm_password_input.setMinimumHeight(44)
        self.confirm_password_input.returnPressed.connect(self._save)

        form = QFormLayout()
        form.setVerticalSpacing(14)
        form.addRow("Password attuale:", self.current_password_input)
        form.addRow("Nuova password:", self.new_password_input)
        form.addRow("Conferma nuova:", self.confirm_password_input)

        cancel_button = QPushButton("Annulla")
        cancel_button.setObjectName("secondaryButton")
        cancel_button.clicked.connect(self.reject)

        save_button = QPushButton("Cambia password")
        save_button.setObjectName("primaryButton")
        save_button.clicked.connect(self._save)

        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(cancel_button)
        buttons.addWidget(save_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(18)
        layout.addWidget(title)
        layout.addLayout(form)
        layout.addStretch()
        layout.addLayout(buttons)

        self._apply_style()
        self.current_password_input.setFocus()

    def _save(self) -> None:
        current_password = self.current_password_input.text()
        new_password = self.new_password_input.text()
        confirmation = self.confirm_password_input.text()

        if not verify_password(current_password, self.current_config):
            QMessageBox.warning(self, "Password errata", "La password attuale non è corretta.")
            self.current_password_input.clear()
            self.current_password_input.setFocus()
            return

        error = validate_new_password(new_password)
        if error is not None:
            QMessageBox.warning(self, "Password non valida", error)
            self.new_password_input.setFocus()
            return

        if new_password != confirmation:
            QMessageBox.warning(
                self, "Password diverse", "La nuova password e la conferma non coincidono."
            )
            self.confirm_password_input.clear()
            self.confirm_password_input.setFocus()
            return

        self.password_record = create_password_record(new_password)
        self.accept()

    def _apply_style(self) -> None:
        _apply_common_style(self)


def _apply_common_style(dialog: QDialog) -> None:
    dialog.setStyleSheet(DIALOG_STYLE)
