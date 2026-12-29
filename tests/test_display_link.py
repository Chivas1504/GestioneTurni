"""Stato della TV sul PC: "TV collegata" / "TV non collegata da X min"."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_reliability as support  # noqa: E402  (prepara anche i percorsi)

from app.controller import AppController
from app.display_link import CHECKING, CONNECTED, DISCONNECTED, DisplayLinkMonitor, describe
from app.protocol import normalise_doctor_state
from app.web_display_server import WebDisplayServer
from app.window import MainWindow
from main import prepare_account_config


def remote(seen_at):
    return {"altro-pc": {"doctor_id": "altro-pc", "display_seen_at": seen_at}}


class DisplayLinkMonitorTests(unittest.TestCase):
    def test_tv_polling_this_pc_is_connected_and_published_every_30_seconds(self):
        monitor = DisplayLinkMonitor("locale", now=0.0)
        self.assertEqual(monitor.status(None, 5.0)["state"], CHECKING)
        self.assertTrue(monitor.should_publish(1.0, 10.0))
        self.assertEqual(monitor.status(1.0, 10.0)["state"], CONNECTED)
        self.assertFalse(monitor.should_publish(1.0, 30.0), "non prima di 30 secondi")
        self.assertTrue(monitor.should_publish(1.0, 40.0))
        self.assertFalse(monitor.should_publish(None, 80.0), "niente conferme senza TV")

    def test_tv_lost_shows_minutes_since_it_was_lost(self):
        monitor = DisplayLinkMonitor("locale", now=0.0)
        monitor.status(1.0, 10.0)
        lost = monitor.status(16.0, 25.0)
        self.assertEqual((lost["state"], lost["minutes"]), (DISCONNECTED, 0))
        self.assertEqual(monitor.status(16.0 + 600, 25.0 + 600)["minutes"], 10)
        self.assertEqual(monitor.status(2.0, 700.0)["state"], CONNECTED, "torna da sola")

    def test_never_seen_after_startup_is_disconnected_without_minutes(self):
        monitor = DisplayLinkMonitor("locale", now=0.0)
        status = monitor.status(None, 41.0)
        self.assertEqual((status["state"], status["minutes"]), (DISCONNECTED, None))

    def test_tv_on_another_pc_counts_only_when_its_confirmation_changes(self):
        monitor = DisplayLinkMonitor("locale", now=0.0)
        # Il primo valore ricevuto puo' essere vecchio: non basta per dire "collegata".
        monitor.observe_state(remote(1000.0), now=1.0)
        self.assertEqual(monitor.status(None, 45.0)["state"], DISCONNECTED)
        monitor.observe_state(remote(1030.0), now=46.0)
        self.assertEqual(monitor.status(None, 50.0)["state"], CONNECTED)
        # Lo stesso valore ripetuto non e' una nuova conferma.
        monitor.observe_state(remote(1030.0), now=100.0)
        self.assertEqual(monitor.status(None, 120.0)["state"], CONNECTED)
        self.assertEqual(monitor.status(None, 122.0)["state"], DISCONNECTED, "oltre 75 s")

    def test_other_pc_clock_is_never_compared(self):
        # L'altro PC ha l'orologio indietro di un'ora: conta solo che il valore cambi.
        monitor = DisplayLinkMonitor("locale", now=0.0)
        monitor.observe_state(remote(10.0), now=1.0)
        monitor.observe_state(remote(40.0), now=31.0)
        self.assertEqual(monitor.status(None, 35.0)["state"], CONNECTED)

    def test_own_state_is_ignored(self):
        monitor = DisplayLinkMonitor("locale", now=0.0)
        monitor.observe_state({"locale": {"display_seen_at": 1.0}}, now=1.0)
        monitor.observe_state({"locale": {"display_seen_at": 2.0}}, now=2.0)
        self.assertEqual(monitor.status(None, 45.0)["state"], DISCONNECTED)

    def test_descriptions(self):
        self.assertEqual(describe({"state": CONNECTED}), "● TV collegata")
        self.assertEqual(describe({"state": DISCONNECTED, "minutes": None}), "● TV non collegata")
        self.assertEqual(describe({"state": DISCONNECTED, "minutes": 0}), "● TV non collegata")
        self.assertEqual(
            describe({"state": DISCONNECTED, "minutes": 12}), "● TV non collegata da 12 min"
        )
        self.assertEqual(
            describe({"state": DISCONNECTED, "minutes": 125}), "● TV non collegata da 2 h 5 min"
        )
        self.assertIn("Verifica", describe({"state": CHECKING}))


class DisplayPollTests(unittest.TestCase):
    def make_server(self):
        return WebDisplayServer(
            state_provider=dict,
            role_provider=lambda: "server",
            server_address_provider=lambda: "192.168.0.10",
            local_address_provider=lambda: "192.168.0.10",
            peer_addresses_provider=list,
        )

    def test_only_other_devices_count_as_the_tv(self):
        server = self.make_server()
        self.assertIsNone(server.seconds_since_display_poll())
        for own in ("127.0.0.1", "::1", "192.168.0.10"):
            server.note_display_poll(own)
        self.assertIsNone(server.seconds_since_display_poll(), "il PC stesso non e' la TV")
        server.note_display_poll("192.168.0.105")
        self.assertLess(server.seconds_since_display_poll(), 1.0)

    def test_display_seen_at_survives_the_network_protocol(self):
        state = normalise_doctor_state({"doctor_id": "medico", "display_seen_at": 1795000000.5})
        self.assertEqual(state["display_seen_at"], 1795000000.5)
        self.assertIsNone(normalise_doctor_state({"doctor_id": "medico"})["display_seen_at"])


class DisplayLinkWindowTests(unittest.TestCase):
    def test_window_shows_tv_status_and_pc_shares_it(self):
        store = support.AccountStore()
        account = store.create("Stato TV", "test-password")
        prepare_account_config(account)
        controller = AppController(store)
        window = MainWindow(controller)
        self.addCleanup(window.close)
        self.assertIn("Verifica", window.tv_link_label.text())

        with patch.object(
            controller.web_display_server, "seconds_since_display_poll", return_value=1.0
        ):
            status = controller.refresh_display_link()
        self.assertEqual(status["state"], CONNECTED)
        self.assertEqual(window.tv_link_label.text(), "● TV collegata")
        self.assertIsNotNone(
            controller.shared_state.get_local_doctor()["display_seen_at"],
            "il PC con la TV lo comunica agli altri PC",
        )

        window.show_display_link({"state": DISCONNECTED, "minutes": 3})
        self.assertEqual(window.tv_link_label.text(), "● TV non collegata da 3 min")
        self.assertEqual(window.tv_link_label.property("link"), DISCONNECTED)

    def test_alert_once_per_interruption_only_with_active_queue(self):
        store = support.AccountStore()
        account = store.create("Avviso TV", "test-password")
        prepare_account_config(account)
        controller = AppController(store)
        window = MainWindow(controller)
        self.addCleanup(window.close)

        def box():
            return getattr(window, "_tv_lost_box", None)

        lost = {"state": DISCONNECTED, "minutes": 2}
        window.show_display_link(lost)
        self.assertIsNone(box(), "coda non attiva: nessun avviso")

        controller.set_queue_active(True)
        support.APP.processEvents()
        window.show_display_link({"state": DISCONNECTED, "minutes": None})
        self.assertIsNone(box(), "TV mai collegata (es. spenta): nessun avviso")
        window.show_display_link({"state": DISCONNECTED, "minutes": 0})
        self.assertIsNone(box(), "meno di un minuto: nessun avviso")

        window.show_display_link(lost)
        first = box()
        self.assertIsNotNone(first)
        self.assertTrue(first.isVisible())
        self.assertFalse(first.isModal(), "non blocca il programma")
        self.assertIn("non risulta collegata", first.text())
        window.show_display_link({"state": DISCONNECTED, "minutes": 5})
        self.assertIs(box(), first, "una sola finestra per interruzione")

        window.show_display_link({"state": CONNECTED, "minutes": None})
        self.assertIsNone(box())
        self.assertFalse(first.isVisible(), "si chiude da sola quando la TV torna")

        window.show_display_link(lost)
        self.assertIsNotNone(box(), "nuova interruzione: nuovo avviso")


if __name__ == "__main__":
    unittest.main()
