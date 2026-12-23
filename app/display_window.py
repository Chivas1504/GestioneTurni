from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.resources import app_icon
from app.shared_state import SharedState
from app.values import (
    clean_queue_mode,
    clean_queue_prefix,
    clean_surname,
    clean_waiting_message,
    safe_number,
)


class DoctorDisplayCard(QFrame):
    def __init__(
        self,
        doctor_id: str,
        doctor_name: str,
        number: int,
        queue_prefix: str = "",
        queue_mode: str = "number",
        current_surname: str = "",
    ) -> None:
        super().__init__()

        self.doctor_id = doctor_id
        self._number = number
        self._queue_prefix = clean_queue_prefix(queue_prefix)
        self._queue_mode = clean_queue_mode(queue_mode)
        self._current_surname = clean_surname(current_surname)

        self.setObjectName("doctorCard")

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.name_label = QLabel(doctor_name)
        self.name_label.setObjectName("displayDoctorName")
        self.name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name_label.setWordWrap(True)

        self.called_label = QLabel(self._called_text())
        self.called_label.setObjectName("displayCalledLabel")
        self.called_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.number_label = QLabel(self._formatted_value())
        self.number_label.setObjectName("displayDoctorNumber")
        self.number_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.number_label.setTextFormat(Qt.TextFormat.PlainText)
        self.number_label.setWordWrap(True)
        self.number_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.status_label = QLabel("Recarsi presso lo studio indicato")
        self.status_label.setObjectName("displayDoctorStatus")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)

        card_layout = QVBoxLayout(self)
        card_layout.setContentsMargins(34, 30, 34, 30)
        card_layout.setSpacing(10)
        card_layout.addWidget(self.name_label)
        card_layout.addSpacing(4)
        card_layout.addWidget(self.called_label)
        card_layout.addStretch()
        card_layout.addWidget(self.number_label, stretch=1)
        card_layout.addStretch()
        card_layout.addWidget(self.status_label)

        self._apply_value_style()
        self._apply_shadow()

    def update_doctor(
        self,
        doctor_name: str,
        number: int,
        queue_prefix: str = "",
        queue_mode: str = "number",
        current_surname: str = "",
    ) -> None:
        self.name_label.setText(doctor_name)

        clean_prefix = clean_queue_prefix(queue_prefix)
        clean_mode = clean_queue_mode(queue_mode)
        surname_value = clean_surname(current_surname)

        if (
            number == self._number
            and clean_prefix == self._queue_prefix
            and clean_mode == self._queue_mode
            and surname_value == self._current_surname
        ):
            return

        self._number = number
        self._queue_prefix = clean_prefix
        self._queue_mode = clean_mode
        self._current_surname = surname_value

        self.called_label.setText(self._called_text())
        self.number_label.setText(self._formatted_value())
        self._apply_value_style()

    def _apply_value_style(self) -> None:
        self.number_label.setProperty("queueMode", self._queue_mode)

        style = self.number_label.style()
        style.unpolish(self.number_label)
        style.polish(self.number_label)
        self.number_label.update()

    def _called_text(self) -> str:
        if self._queue_mode == "surname":
            return "PAZIENTE CHIAMATO"
        return "NUMERO CHIAMATO"

    def _formatted_value(self) -> str:
        if self._queue_mode == "surname":
            return self._current_surname.upper() if self._current_surname else "—"
        return f"{self._queue_prefix}{self._number}"

    def _apply_shadow(self) -> None:
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(24, 54, 68, 18))
        self.setGraphicsEffect(shadow)


class DisplayWindow(QMainWindow):
    def __init__(self, shared_state: SharedState) -> None:
        super().__init__()

        self.setWindowIcon(app_icon())

        self.shared_state = shared_state
        self.doctor_cards: dict[str, DoctorDisplayCard] = {}

        self.setWindowTitle("Gestione Turni - Display")
        self.setMinimumSize(900, 600)
        self.resize(1280, 720)

        self._build_interface()
        self._apply_style()
        self._start_clock()

        self.shared_state.state_changed.connect(self.update_display)

        self.update_clock()
        self.update_display(self.shared_state.get_all())

    def _build_interface(self) -> None:
        central_widget = QWidget()
        central_widget.setObjectName("displayCentralWidget")
        self.setCentralWidget(central_widget)

        self.brand_label = QLabel("STUDIO MEDICO")
        self.brand_label.setObjectName("displayBrand")
        self.brand_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.title_label = QLabel("Sala d’attesa")
        self.title_label.setObjectName("displayTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.clock_label = QLabel()
        self.clock_label.setObjectName("displayClock")
        self.clock_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(20)
        header_layout.addWidget(self.brand_label, stretch=1)
        header_layout.addWidget(self.title_label, stretch=2)
        header_layout.addWidget(self.clock_label, stretch=1)

        self.header_line = QFrame()
        self.header_line.setObjectName("displayHeaderLine")
        self.header_line.setFrameShape(QFrame.Shape.HLine)

        self.empty_container = QFrame()
        self.empty_container.setObjectName("emptyContainer")

        self.empty_title_label = QLabel("In attesa delle chiamate")
        self.empty_title_label.setObjectName("displayEmptyTitle")
        self.empty_title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.empty_message_label = QLabel(
            "Le chiamate compariranno su questo schermo all’apertura degli ambulatori."
        )
        self.empty_message_label.setObjectName("displayEmptyMessage")
        self.empty_message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_message_label.setWordWrap(True)

        empty_layout = QVBoxLayout(self.empty_container)
        empty_layout.setContentsMargins(40, 40, 40, 40)
        empty_layout.setSpacing(18)
        empty_layout.addStretch()
        empty_layout.addWidget(self.empty_title_label)
        empty_layout.addWidget(self.empty_message_label)
        empty_layout.addStretch()

        self.cards_container = QWidget()
        self.cards_container.setObjectName("cardsContainer")

        self.cards_layout = QHBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(28)

        self.footer_line = QFrame()
        self.footer_line.setObjectName("displayFooterLine")
        self.footer_line.setFrameShape(QFrame.Shape.HLine)

        self.footer_label = QLabel(
            "Attendere il proprio turno e controllare la chiamata sullo schermo"
        )
        self.footer_label.setObjectName("displayFooter")
        self.footer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.footer_label.setWordWrap(True)

        # Avviso scritto dai medici per la sala d'attesa.
        self.notice_label = QLabel()
        self.notice_label.setObjectName("displayNotice")
        self.notice_label.setTextFormat(Qt.TextFormat.PlainText)
        self.notice_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.notice_label.setWordWrap(True)
        self.notice_label.hide()

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(42, 24, 42, 26)
        main_layout.setSpacing(18)
        main_layout.addLayout(header_layout)
        main_layout.addWidget(self.header_line)
        main_layout.addWidget(self.empty_container, stretch=1)
        main_layout.addWidget(self.cards_container, stretch=1)
        main_layout.addWidget(self.notice_label)
        main_layout.addWidget(self.footer_line)
        main_layout.addWidget(self.footer_label)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background-color: #f4f7f9;
            }

            QWidget#displayCentralWidget {
                background-color: #f4f7f9;
            }

            QWidget#cardsContainer {
                background-color: transparent;
            }

            QLabel#displayBrand {
                color: #147d75;
                font-size: 22px;
                font-weight: 700;
                letter-spacing: 2px;
            }

            QLabel#displayTitle {
                color: #183644;
                font-size: 38px;
                font-weight: 600;
                letter-spacing: 0px;
            }

            QLabel#displayClock {
                color: #526e7a;
                font-size: 32px;
                font-weight: 600;
            }

            QFrame#displayHeaderLine,
            QFrame#displayFooterLine {
                background-color: #dfe7ec;
                border: none;
                min-height: 1px;
                max-height: 1px;
            }

            QFrame#emptyContainer {
                background-color: #ffffff;
                border: 1px solid #dfe7ec;
                border-radius: 18px;
            }

            QLabel#displayEmptyTitle {
                color: #183644;
                font-size: 42px;
                font-weight: 600;
            }

            QLabel#displayEmptyMessage {
                color: #667d89;
                font-size: 24px;
                font-weight: 500;
            }

            QFrame#doctorCard {
                background-color: #ffffff;
                border-radius: 18px;
                border: 1px solid #dfe7ec;
                border-top: 7px solid #147d75;
            }

            QLabel#displayDoctorName {
                color: #183644;
                font-size: 38px;
                font-weight: 600;
            }

            QLabel#displayCalledLabel {
                color: #667d89;
                font-size: 17px;
                font-weight: 600;
                letter-spacing: 2px;
            }

            QLabel#displayDoctorNumber {
                color: #147d75;
                font-size: 250px;
                font-weight: 600;
            }

            QLabel#displayDoctorNumber[queueMode="surname"] {
                font-size: 80px;
            }

            QLabel#displayDoctorStatus {
                color: #526e7a;
                font-size: 20px;
                font-weight: 600;
            }

            QLabel#displayNotice {
                background-color: #fff4d6;
                border: 2px solid #f0c75e;
                border-radius: 14px;
                color: #5a4300;
                font-size: 30px;
                font-weight: 600;
                padding: 14px 28px;
            }

            QLabel#displayFooter {
                color: #526e7a;
                font-size: 22px;
                font-weight: 600;
            }
            """
        )

    def _start_clock(self) -> None:
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)

    def update_clock(self) -> None:
        self.clock_label.setText(datetime.now().strftime("%H:%M"))

    def apply_preferences(self, *, show_clock: bool) -> None:
        self.clock_label.setVisible(bool(show_clock))

    def update_display(self, complete_state: object) -> None:
        if not isinstance(complete_state, dict):
            return

        self._update_notice(complete_state)
        active_doctors = self._extract_active_doctors(complete_state)

        if not active_doctors:
            self._show_empty_state()
            return

        self._show_active_queues(active_doctors)

    def _update_notice(self, complete_state: dict[str, Any]) -> None:
        messages: list[str] = []
        for doctor_state in complete_state.values():
            if not isinstance(doctor_state, dict):
                continue
            message = clean_waiting_message(doctor_state.get("waiting_message", ""))
            if message and message not in messages:
                messages.append(message)
        self.notice_label.setText("  ·  ".join(messages))
        self.notice_label.setVisible(bool(messages))

    def _extract_active_doctors(self, complete_state: dict[str, Any]) -> list[dict[str, Any]]:
        active_doctors: list[dict[str, Any]] = []

        for doctor_id, doctor_state in complete_state.items():
            doctor_id = str(doctor_id).strip()
            if not doctor_id or not isinstance(doctor_state, dict):
                continue
            if not bool(doctor_state.get("queue_active", False)):
                continue

            doctor_name = str(doctor_state.get("doctor_name", "Medico")).strip()

            active_doctors.append(
                {
                    "doctor_id": doctor_id,
                    "doctor_name": doctor_name or "Medico",
                    "queue_prefix": str(doctor_state.get("queue_prefix", "")).strip().upper()[:1],
                    "queue_mode": (
                        "surname"
                        if str(doctor_state.get("queue_mode", "number")).strip().lower()
                        == "surname"
                        else "number"
                    ),
                    "current_surname": " ".join(
                        str(doctor_state.get("current_surname", "")).strip().split()
                    )[:80],
                    "number": safe_number(doctor_state.get("number", 0)),
                }
            )

        return active_doctors

    def _show_empty_state(self) -> None:
        self._clear_cards()
        self.cards_container.hide()
        self.footer_label.hide()
        self.footer_line.hide()
        self.empty_container.show()

    def _show_active_queues(self, active_doctors: list[dict[str, Any]]) -> None:
        self.empty_container.hide()
        self.cards_container.show()
        self.footer_line.show()
        self.footer_label.show()

        active_ids = {str(doctor["doctor_id"]) for doctor in active_doctors}

        for doctor_id in list(self.doctor_cards):
            if doctor_id in active_ids:
                continue

            card = self.doctor_cards.pop(doctor_id)
            self.cards_layout.removeWidget(card)
            card.deleteLater()

        for doctor in active_doctors:
            doctor_id = str(doctor["doctor_id"])
            doctor_name = str(doctor["doctor_name"])
            number = safe_number(doctor["number"])
            queue_prefix = str(doctor.get("queue_prefix", ""))
            queue_mode = str(doctor.get("queue_mode", "number"))
            current_surname = str(doctor.get("current_surname", ""))

            existing_card = self.doctor_cards.get(doctor_id)

            if existing_card is None:
                card = DoctorDisplayCard(
                    doctor_id=doctor_id,
                    doctor_name=doctor_name,
                    number=number,
                    queue_prefix=queue_prefix,
                    queue_mode=queue_mode,
                    current_surname=current_surname,
                )
                self.doctor_cards[doctor_id] = card
                self.cards_layout.addWidget(card, stretch=1)
            else:
                existing_card.update_doctor(
                    doctor_name=doctor_name,
                    number=number,
                    queue_prefix=queue_prefix,
                    queue_mode=queue_mode,
                    current_surname=current_surname,
                )

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in {Qt.Key.Key_Escape, Qt.Key.Key_F11}:
            self.toggle_fullscreen()
            return

        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        self.toggle_fullscreen()
        super().mouseDoubleClickEvent(event)

    def _clear_cards(self) -> None:
        for card in self.doctor_cards.values():
            self.cards_layout.removeWidget(card)
            card.deleteLater()

        self.doctor_cards.clear()
