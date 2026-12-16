from __future__ import annotations

import logging
import time

from typing import Any

from PySide6.QtCore import QObject, Signal, QTimer, Qt
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from app.config import load_config, save_config
from app.accounts import AccountStore
from app.history_storage import (
    end_daily_queue,
    record_patient_visit,
    start_daily_queue,
    update_daily_queue,
)
from app.network import NetworkManager
from app.settings_dialog import SettingsDialog
from app.shared_state import SharedState
from app.storage import load_turns, save_turns
from app.sync_manager import SyncManager
from app.web_display_server import WebDisplayServer


LOGGER = logging.getLogger(__name__)


class AppController(QObject):

    state_changed = Signal(object)

    network_role_changed = Signal(str)
    network_status_changed = Signal(str)
    server_address_changed = Signal(str)
    sync_status_changed = Signal(str)

    settings_changed = Signal(object)
    patient_timer_changed = Signal(object)

    def __init__(self, account_store: AccountStore | None = None) -> None:
        super().__init__()
        self.account_store = account_store or AccountStore()

        self.config = load_config()

        self.doctor_id = str(
            self.config.get(
                "doctor_id",
                "",
            )
        )

        self.doctor_name = str(
            self.config.get(
                "doctor_name",
                "",
            )
        ).strip()

        self.queue_prefix = self._clean_queue_prefix(
            self.config.get("queue_prefix", "")
        )

        self.queue_mode = self._clean_queue_mode(
            self.config.get("queue_mode", "number")
        )
        self.current_surname = self._clean_surname(
            self.config.get("current_surname", "")
        )

        self.queue_active = bool(
            self.config.get(
                "queue_active",
                False,
            )
        )

        self._patient_started_at = self._safe_timestamp(
            self.config.get("patient_started_at")
        )
        self._patient_number = self._safe_optional_number(
            self.config.get("patient_number")
        )
        self._patient_prefix = self._clean_queue_prefix(
            self.config.get("patient_prefix", "")
        )
        self._patient_paused_at = self._safe_timestamp(
            self.config.get("patient_paused_at")
        )

        if not self.queue_active:
            self._clear_patient_timer_state(save=True)

        turns = load_turns()

        current_number = self._safe_number(
            turns.get(
                self.doctor_id,
                0,
            )
        )

        self.shared_state = SharedState(
            local_doctor_id=self.doctor_id,
            local_doctor_name=self.doctor_name,
            local_queue_prefix=self.queue_prefix,
            local_queue_mode=self.queue_mode,
            local_current_surname=self.current_surname,
            local_number=current_number,
            local_queue_active=self.queue_active,
            local_patient_started_at=self._patient_started_at,
            local_patient_number=self._patient_number,
            local_patient_prefix=self._patient_prefix,
            local_patient_paused_at=self._patient_paused_at,
        )

        self.sync_manager = SyncManager(
            self.shared_state
        )

        self.network_manager = NetworkManager(self.doctor_id)
        self.network_manager.set_account_store(self.account_store)

        self.web_display_server = WebDisplayServer(
            state_provider=self.shared_state.get_all,
            role_provider=lambda: self.network_manager.role,
            server_address_provider=(
                lambda: self.network_manager.server_address
            ),
            local_address_provider=(
                lambda: self.network_manager.local_address
            ),
            peer_addresses_provider=(
                lambda: self.network_manager.peer_addresses
            ),
        )

        self.display_window = None
        self.history_window = None
        self.dashboard_window = None
        self._account_deleted = False

        # Protegge per pochi secondi gli aggiornamenti locali del timer da
        # eventuali snapshot di rete arrivati in ritardo.
        self._patient_timer_sync_guard_until = 0.0

        self._connect_components()

        if self.queue_active:
            self._ensure_history_started()

    def _connect_components(self) -> None:
        self.shared_state.state_changed.connect(
            self._on_shared_state_changed
        )

        self.sync_manager.outbound_message.connect(
            self.network_manager.send_message
        )

        self.sync_manager.sync_status_changed.connect(
            self.sync_status_changed.emit
        )

        self.network_manager.message_received.connect(
            self.sync_manager.handle_network_message,
            Qt.ConnectionType.BlockingQueuedConnection,
        )
        self.network_manager.account_records_received.connect(
            self._on_account_records_received
        )

        self.network_manager.role_changed.connect(
            self.sync_manager.set_network_role
        )

        self.network_manager.role_changed.connect(
            self.network_role_changed.emit
        )

        self.network_manager.status_changed.connect(
            self.network_status_changed.emit
        )

        self.network_manager.server_address_changed.connect(
            self.server_address_changed.emit
        )

    def _on_account_records_received(self, records: object) -> None:
        self.account_store.merge_records(
            records,
            authoritative=True,
        )

        if isinstance(records, list):
            for record in records:
                if not isinstance(record, dict) or not bool(record.get("deleted", False)):
                    continue
                deleted_id = str(record.get("doctor_id", "")).strip()
                if deleted_id:
                    self.shared_state.remove_doctor(deleted_id)
                if deleted_id == self.doctor_id and not self._account_deleted:
                    self._account_deleted = True
                    QMessageBox.information(
                        None,
                        "Account eliminato",
                        "Questo account è stato eliminato da un altro computer. "
                        "Gestione Turni verrà chiuso.",
                    )
                    QTimer.singleShot(0, QApplication.closeAllWindows)
                    return

        account = self.account_store.get(self.doctor_id)
        if account is None:
            return

        account_queue_mode = self._clean_queue_mode(
            account.get("queue_mode", self.queue_mode)
        )

        local_shared_mode = self._clean_queue_mode(
            self.shared_state.get_local_doctor().get(
                "queue_mode",
                self.queue_mode,
            )
        )

        mode_changed = account_queue_mode != self.queue_mode
        shared_mode_changed = account_queue_mode != local_shared_mode

        changed = False
        for key in (
            "patient_time_warning_enabled",
            "patient_time_warning_minutes",
            "patient_time_warning_sound_enabled",
            "queue_mode",
            "password_salt",
            "password_hash",
            "password_iterations",
        ):
            if key in account and self.config.get(key) != account.get(key):
                self.config[key] = account.get(key)
                changed = True

        if mode_changed or shared_mode_changed:
            self.queue_mode = account_queue_mode
            self.config["queue_mode"] = self.queue_mode

            if mode_changed:
                self.current_surname = ""
                self.config["current_surname"] = ""

            # Riconcilia SEMPRE SharedState con la preferenza account.
            # Questo evita il caso in cui self.queue_mode sia già corretto
            # ma la UI/card sia rimasta bloccata sulla modalità precedente.
            self.shared_state.update_local(
                queue_mode=self.queue_mode,
                current_surname=(
                    ""
                    if mode_changed
                    else self.current_surname
                ),
                broadcast=False,
            )
            changed = True

        if changed:
            save_config(self.config)
            self.settings_changed.emit(dict(self.config))

    def start(self) -> None:
        LOGGER.info("Avvio rete per il profilo %s", self.doctor_id)
        self.web_display_server.start()
        self.network_manager.start()

    def close(self) -> None:
        LOGGER.info("Chiusura controller per il profilo %s", self.doctor_id)
        self.sync_manager.notify_local_disconnect()
        self.shared_state.mark_local_offline()
        self.network_manager.stop()
        self.web_display_server.stop()

        if self.display_window is not None:
            self.display_window.close()
            self.display_window = None

        if self.history_window is not None:
            self.history_window.close()
            self.history_window = None

        if self.dashboard_window is not None:
            self.dashboard_window.close()
            self.dashboard_window = None

    def open_dashboard(
        self,
        parent=None,
    ) -> None:
        host = parent.window() if parent is not None else None
        if host is not None and hasattr(host, "show_page"):
            host.show_page("dashboard")
            return
        from app.dashboard_dialog import DashboardDialog

        if self.dashboard_window is None:
            self.dashboard_window = DashboardDialog(
                controller=self,
                parent=parent,
            )

            self.dashboard_window.destroyed.connect(
                self._on_dashboard_destroyed
            )
        else:
            self.dashboard_window.refresh_dashboard()

        self.dashboard_window.show()
        self.dashboard_window.raise_()
        self.dashboard_window.activateWindow()

    def _on_dashboard_destroyed(self) -> None:
        self.dashboard_window = None

    def open_history(
        self,
        parent=None,
    ) -> None:
        host = parent.window() if parent is not None else None
        if host is not None and hasattr(host, "show_page"):
            host.show_page("history")
            return
        from app.history_dialog import HistoryDialog

        if self.history_window is None:
            self.history_window = HistoryDialog(
                doctor_id=self.doctor_id,
                doctor_name=self.doctor_name,
                parent=parent,
            )

            self.history_window.destroyed.connect(
                self._on_history_destroyed
            )
        else:
            self.history_window.doctor_name = (
                self.doctor_name
            )

            self.history_window.doctor_label.setText(
                self.doctor_name
            )

            self.history_window.refresh_history()

        self.history_window.show()
        self.history_window.raise_()
        self.history_window.activateWindow()

    def _on_history_destroyed(self) -> None:
        self.history_window = None

    def open_settings(
        self,
        parent=None,
    ) -> None:
        host = parent.window() if parent is not None else None
        if host is not None and hasattr(host, "show_page"):
            host.show_page("settings")
            return
        dialog = SettingsDialog(
            current_config=self.config,
            delete_account_callback=self.delete_current_account,
            parent=parent,
        )

        if (
            dialog.exec()
            != QDialog.DialogCode.Accepted
        ):
            return

        if dialog.account_deleted:
            QTimer.singleShot(0, QApplication.closeAllWindows)
            return

        if dialog.saved_settings is None:
            return

        self.apply_settings(dialog.saved_settings)

    def set_queue_prefix(self, prefix: str) -> None:
        prefix = self._clean_queue_prefix(prefix)
        if prefix != self.queue_prefix:
            self.apply_settings({"queue_prefix": prefix})

    def set_queue_mode(self, mode: str) -> None:
        mode = self._clean_queue_mode(mode)
        if mode != self.queue_mode:
            self.apply_settings({"queue_mode": mode})

    def apply_settings(self, settings: dict[str, Any]) -> None:
        new_name = str(
            settings.get(
                "doctor_name",
                self.doctor_name,
            )
        ).strip()

        new_prefix = self._clean_queue_prefix(
            settings.get("queue_prefix", self.queue_prefix)
        )
        new_queue_mode = self._clean_queue_mode(
            settings.get("queue_mode", self.queue_mode)
        )

        local_shared_mode = self._clean_queue_mode(
            self.shared_state.get_local_doctor().get(
                "queue_mode",
                self.queue_mode,
            )
        )

        mode_changed = new_queue_mode != self.queue_mode
        shared_mode_changed = new_queue_mode != local_shared_mode

        self.config.update(settings)
        self.config["queue_prefix"] = new_prefix
        self.config["queue_mode"] = new_queue_mode
        if mode_changed:
            self.current_surname = ""
            self.config["current_surname"] = ""
            self._clear_patient_timer_state(save=False)
        save_config(self.config)

        account_record = self.account_store.update_account(
            self.doctor_id,
            self.config,
        )
        if account_record is not None:
            self.network_manager.publish_account_record(account_record)

        if new_name != self.doctor_name:
            self.doctor_name = new_name

            self.shared_state.update_local(
                doctor_name=new_name
            )

            if self.queue_active:
                update_daily_queue(
                    doctor_id=self.doctor_id,
                    doctor_name=self.doctor_name,
                    current_number=(
                        self.get_local_number()
                    ),
                )

        if new_prefix != self.queue_prefix:
            self.queue_prefix = new_prefix
            self.shared_state.update_local(
                queue_prefix=self.queue_prefix
            )

        if mode_changed or shared_mode_changed:
            self.queue_mode = new_queue_mode

            # Anche se il controller pensa di essere già nella modalità
            # selezionata, forziamo la riconciliazione con SharedState:
            # è SharedState che alimenta la card della finestra principale.
            self.shared_state.update_local(
                queue_mode=self.queue_mode,
                current_surname=(
                    ""
                    if mode_changed
                    else self.current_surname
                ),
            )

            if mode_changed:
                self._sync_patient_timer_state()
                self.patient_timer_changed.emit(
                    self.get_current_patient_timer()
                )

        self.settings_changed.emit(
            dict(self.config)
        )

        if self.display_window is not None:
            self.display_window.apply_preferences(
                show_clock=bool(
                    self.config.get(
                        "display_show_clock",
                        True,
                    )
                )
            )

        if self.history_window is not None:
            self.history_window.doctor_name = (
                self.doctor_name
            )

            self.history_window.doctor_label.setText(
                self.doctor_name
            )

            self.history_window.refresh_history()

        if self.dashboard_window is not None:
            self.dashboard_window.refresh_dashboard()

    def delete_current_account(self, password: str) -> tuple[bool, str]:
        if self._account_deleted:
            return False, "L'account è già stato eliminato."

        clean_password = str(password)
        try:
            if self.network_manager.role == "server":
                record = self.account_store.delete(self.doctor_id, clean_password)
            else:
                server = self.network_manager.server_address or None
                response = NetworkManager.account_rpc(
                    {
                        "type": "GESTIONE_TURNI_ACCOUNT_DELETE",
                        "doctor_id": self.doctor_id,
                        "password": clean_password,
                    },
                    server,
                )
                if not response:
                    return False, "Server non raggiungibile. Riprova tra qualche secondo."
                if not bool(response.get("ok", False)):
                    return False, str(response.get("error") or "Password non corretta o eliminazione non riuscita.")
                record = response.get("record")
                if not isinstance(record, dict):
                    return False, "Risposta del server non valida."
                self.account_store.merge_records([record])

            self._account_deleted = True
            self.shared_state.remove_doctor(self.doctor_id)
            self.network_manager.publish_account_record(record)
            return True, "Account eliminato."
        except ValueError as exc:
            return False, str(exc)
        except OSError:
            return False, "Impossibile eliminare alcuni dati locali. Riprova."

    def open_display(self) -> None:
        from app.display_window import DisplayWindow

        if self.display_window is None:
            self.display_window = DisplayWindow(
                self.shared_state
            )

            self.display_window.destroyed.connect(
                self._on_display_destroyed
            )

        self.display_window.apply_preferences(
            show_clock=bool(
                self.config.get(
                    "display_show_clock",
                    True,
                )
            )
        )

        if bool(
            self.config.get(
                "display_fullscreen",
                False,
            )
        ):
            self.display_window.showFullScreen()
        else:
            self.display_window.showNormal()

        self.display_window.raise_()
        self.display_window.activateWindow()

    def _on_display_destroyed(self) -> None:
        self.display_window = None

    def get_local_state(
        self,
    ) -> dict[str, Any]:
        return self.shared_state.get_local_doctor()

    def get_complete_state(
        self,
    ) -> dict[str, dict[str, Any]]:
        return self.shared_state.get_all()

    def set_number(
        self,
        number: int,
        action: str = "set",
    ) -> None:
        safe_number = self._safe_number(number)
        old_number = self.get_local_number()
        clean_action = str(action or "set").strip().lower()

        valid_increment = (
            clean_action == "increment"
            and safe_number == old_number + 1
        )

        LOGGER.info(
            "Aggiornamento numero %s: %s (%s)",
            self.doctor_id,
            safe_number,
            clean_action,
        )

        try:
            turns = load_turns()
            turns[self.doctor_id] = safe_number
            save_turns(turns)
        except OSError as exc:
            LOGGER.exception("Numero non salvato")
            QMessageBox.warning(None, "Numero non modificato", str(exc))
            return

        if (self.queue_active and valid_increment) or clean_action == "reset":
            self._finish_current_patient()

        self.shared_state.update_local(
            number=safe_number
        )

        if self.queue_active:
            update_daily_queue(
                doctor_id=self.doctor_id,
                doctor_name=self.doctor_name,
                current_number=safe_number,
            )

        if self.queue_active and valid_increment:
            self._start_patient_timer(safe_number)

        if self.history_window is not None:
            self.history_window.refresh_history()

        if self.dashboard_window is not None:
            self.dashboard_window.refresh_dashboard()

    def get_local_number(self) -> int:
        return self._safe_number(
            self.get_local_state().get(
                "number",
                0,
            )
        )

    def set_surname(self, surname: str) -> None:
        clean_surname = self._clean_surname(surname)
        if clean_surname == self.current_surname and not (
            self.queue_mode == "surname" and self.queue_active and clean_surname
        ):
            return

        LOGGER.info(
            "Aggiornamento cognome chiamato %s",
            self.doctor_id,
        )

        # In modalità cognome ogni nuova chiamata corrisponde a un nuovo
        # paziente: chiudiamo il timer precedente prima di avviare il nuovo.
        if self.queue_mode == "surname" and self.queue_active:
            self._finish_current_patient()

        self.current_surname = clean_surname
        self.config["current_surname"] = self.current_surname
        save_config(self.config)

        self.shared_state.update_local(
            current_surname=self.current_surname
        )

        if self.queue_mode == "surname" and self.queue_active and clean_surname:
            self._start_patient_timer(
                self.get_local_number()
            )

    def can_recall(self) -> bool:
        if not self.queue_active:
            return False
        if self.queue_mode == "surname":
            return bool(self.current_surname)
        return self.get_local_number() > 0

    def recall_current(self) -> None:
        """Richiama il paziente attuale: non cambia numero, timer o storico."""
        if not self.can_recall():
            return
        LOGGER.info("Richiamo chiamata attuale %s", self.doctor_id)
        self.shared_state.recall_local()

    def get_current_surname(self) -> str:
        return self.current_surname

    def set_queue_active(
        self,
        queue_active: bool,
    ) -> None:
        new_queue_active = bool(
            queue_active
        )

        if new_queue_active == self.queue_active:
            return

        LOGGER.info(
            "Stato coda %s: %s",
            self.doctor_id,
            "attiva" if new_queue_active else "terminata",
        )

        current_number = (
            self.get_local_number()
        )

        if new_queue_active:
            start_daily_queue(
                doctor_id=self.doctor_id,
                doctor_name=self.doctor_name,
                starting_number=current_number,
            )
        else:
            self._finish_current_patient()
            if self.queue_mode == "surname" and self.current_surname:
                self.current_surname = ""
                self.config["current_surname"] = ""
                self.shared_state.update_local(current_surname="")
            end_daily_queue(
                doctor_id=self.doctor_id,
                doctor_name=self.doctor_name,
                final_number=current_number,
            )

        self.queue_active = new_queue_active

        self.config["queue_active"] = (
            self.queue_active
        )
        save_config(self.config)

        self.shared_state.update_local(
            queue_active=self.queue_active
        )

        if self.queue_active and (self.queue_mode == "number" or self.current_surname):
            self._start_patient_timer(current_number)

        if self.history_window is not None:
            self.history_window.refresh_history()

        if self.dashboard_window is not None:
            self.dashboard_window.refresh_dashboard()

    def get_current_patient_timer(self) -> dict[str, Any]:
        active = (
            self._patient_started_at is not None
            and self._patient_number is not None
        )
        return {
            "active": active,
            "started_at": self._patient_started_at,
            "number": self._patient_number,
            "queue_prefix": self._patient_prefix,
            "paused": active and self._patient_paused_at is not None,
            "paused_at": self._patient_paused_at,
            "ticket": (
                (
                    self.current_surname
                    if self.queue_mode == "surname"
                    else f"{self._patient_prefix}{self._patient_number}"
                )
                if active
                else ""
            ),
        }

    def toggle_patient_timer_pause(self) -> None:
        if self._patient_started_at is None or self._patient_number is None:
            return

        self._guard_local_patient_timer_update()
        now = time.time()
        if self._patient_paused_at is None:
            self._patient_paused_at = now
        else:
            paused_duration = max(0.0, now - self._patient_paused_at)
            self._patient_started_at += paused_duration
            self._patient_paused_at = None

        self._save_patient_timer_state()
        self._sync_patient_timer_state()
        self.patient_timer_changed.emit(self.get_current_patient_timer())

    def _start_patient_timer(self, patient_number: int) -> None:
        self._guard_local_patient_timer_update()
        self._patient_started_at = time.time()
        self._patient_number = self._safe_number(patient_number)
        self._patient_prefix = self.queue_prefix
        self._patient_paused_at = None
        self._save_patient_timer_state()
        self._sync_patient_timer_state()
        self.patient_timer_changed.emit(
            self.get_current_patient_timer()
        )

    def _finish_current_patient(self) -> None:
        if (
            self._patient_started_at is None
            or self._patient_number is None
        ):
            return

        self._guard_local_patient_timer_update()

        ended_at = (
            self._patient_paused_at
            if self._patient_paused_at is not None
            else time.time()
        )
        if self.queue_mode != "surname":
            try:
                record_patient_visit(
                    doctor_id=self.doctor_id,
                    doctor_name=self.doctor_name,
                    queue_prefix=self._patient_prefix,
                    patient_number=self._patient_number,
                    started_at_epoch=self._patient_started_at,
                    ended_at_epoch=ended_at,
                )
            except (OSError, ValueError, TypeError):
                LOGGER.exception(
                    "Impossibile registrare la durata del paziente %s",
                    self._patient_number,
                )

        self._clear_patient_timer_state(save=True)
        self._sync_patient_timer_state()
        self.patient_timer_changed.emit(
            self.get_current_patient_timer()
        )

    def _guard_local_patient_timer_update(self) -> None:
        # Il round-trip di rete è normalmente < 2 s. Una finestra di 4 s
        # impedisce a uno snapshot precedente del Server di cancellare o
        # ripristinare subito un timer appena modificato localmente.
        self._patient_timer_sync_guard_until = (
            time.monotonic() + 4.0
        )

    def _sync_patient_timer_state(self) -> None:
        self.shared_state.update_local_patient_timer(
            started_at=self._patient_started_at,
            patient_number=self._patient_number,
            patient_prefix=self._patient_prefix,
            paused_at=self._patient_paused_at,
        )

    def _save_patient_timer_state(self) -> None:
        self.config["patient_started_at"] = self._patient_started_at
        self.config["patient_number"] = self._patient_number
        self.config["patient_prefix"] = self._patient_prefix
        if self._patient_paused_at is None:
            self.config.pop("patient_paused_at", None)
        else:
            self.config["patient_paused_at"] = self._patient_paused_at
        save_config(self.config)

    def _clear_patient_timer_state(self, *, save: bool) -> None:
        self._patient_started_at = None
        self._patient_number = None
        self._patient_prefix = ""
        self._patient_paused_at = None
        self.config.pop("patient_started_at", None)
        self.config.pop("patient_number", None)
        self.config.pop("patient_prefix", None)
        self.config.pop("patient_paused_at", None)
        if save:
            save_config(self.config)

    def toggle_queue(self) -> None:
        self.set_queue_active(
            not self.queue_active
        )

    def _ensure_history_started(self) -> None:
        try:
            start_daily_queue(
                doctor_id=self.doctor_id,
                doctor_name=self.doctor_name,
                starting_number=(
                    self.get_local_number()
                ),
            )
        except ValueError:
            return

    def _on_shared_state_changed(
        self,
        complete_state: object,
    ) -> None:
        if self._account_deleted:
            return
        if not isinstance(
            complete_state,
            dict,
        ):
            return

        local_state = complete_state.get(
            self.doctor_id
        )

        if isinstance(
            local_state,
            dict,
        ):
            self.doctor_name = str(
                local_state.get(
                    "doctor_name",
                    self.doctor_name,
                )
            ).strip()

            self.queue_active = bool(
                local_state.get(
                    "queue_active",
                    self.queue_active,
                )
            )
            self.queue_prefix = self._clean_queue_prefix(
                local_state.get("queue_prefix", self.queue_prefix)
            )
            self.queue_mode = self._clean_queue_mode(
                local_state.get("queue_mode", self.queue_mode)
            )
            self.current_surname = self._clean_surname(
                local_state.get("current_surname", self.current_surname)
            )
            try:
                turns = load_turns()
                next_number = self._safe_number(local_state.get("number", 0))
                if turns.get(self.doctor_id) != next_number:
                    turns[self.doctor_id] = next_number
                    save_turns(turns)
            except OSError:
                LOGGER.exception("Stato ricevuto ma impossibile salvare il numero")
                self.sync_status_changed.emit("Errore di salvataggio: controllare il file dei turni.")
            self.config["queue_active"] = self.queue_active
            self.config["doctor_name"] = self.doctor_name
            self.config["queue_prefix"] = self.queue_prefix
            self.config["queue_mode"] = self.queue_mode
            self.config["current_surname"] = self.current_surname

            remote_started_at = self._safe_timestamp(local_state.get("patient_started_at"))
            remote_number = self._safe_optional_number(local_state.get("patient_number"))
            remote_prefix = self._clean_queue_prefix(local_state.get("patient_prefix", ""))
            remote_paused_at = self._safe_timestamp(local_state.get("patient_paused_at"))
            remote_timer = (
                remote_started_at,
                remote_number,
                remote_prefix,
                remote_paused_at,
            )
            local_timer = (
                self._patient_started_at,
                self._patient_number,
                self._patient_prefix,
                self._patient_paused_at,
            )

            # Subito dopo un'azione locale sul timer possono arrivare dal
            # Server snapshot precedenti al DOCTOR_UPDATE appena inviato.
            # Non devono cancellare/riattivare il timer sul PC della dottoressa.
            ignore_stale_timer_snapshot = (
                time.monotonic() < self._patient_timer_sync_guard_until
                and remote_timer != local_timer
            )

            if not ignore_stale_timer_snapshot:
                timer_changed = remote_timer != local_timer
                self._patient_started_at = remote_started_at
                self._patient_number = remote_number
                self._patient_prefix = remote_prefix
                self._patient_paused_at = remote_paused_at
                if self._patient_started_at is None or self._patient_number is None:
                    self._patient_started_at = None
                    self._patient_number = None
                    self._patient_prefix = ""
                    self._patient_paused_at = None
                self._save_patient_timer_state()

                if timer_changed:
                    self.patient_timer_changed.emit(
                        self.get_current_patient_timer()
                    )

        self.state_changed.emit(
            complete_state
        )

    @staticmethod
    def _clean_queue_prefix(value: object) -> str:
        text = str(value or "").strip().upper()
        if not text:
            return ""
        first = text[0]
        return first if "A" <= first <= "Z" else ""

    @staticmethod
    def _clean_queue_mode(value: object) -> str:
        return "surname" if str(value or "").strip().lower() == "surname" else "number"

    @staticmethod
    def _clean_surname(value: object) -> str:
        return " ".join(str(value or "").strip().split())[:60]

    @staticmethod
    def _safe_timestamp(value: object) -> float | None:
        if value is None:
            return None
        try:
            timestamp = float(value)
        except (TypeError, ValueError):
            return None
        if timestamp <= 0:
            return None
        return timestamp

    @staticmethod
    def _safe_optional_number(value: object) -> int | None:
        if value is None:
            return None
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _safe_number(
        value: Any,
    ) -> int:
        try:
            return max(
                0,
                int(value),
            )
        except (
            TypeError,
            ValueError,
        ):
            return 0
