"""Retry saved audio into a review surface, never into a stale external target."""

import uuid
from pathlib import Path
from types import SimpleNamespace

import structlog
from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import QMessageBox

from app.processor_thread import ProcessorThread
from app.signal_bridges import RecordingState
from audio.recording_session import RecordingSession
from services.dictation_recovery import DictationRecoveryStore
from ui.overlay.pill_state import PillState

logger = structlog.get_logger(__name__)


class RecoveryMixin:
    def _discard_completed_recovery(self, session):
        if getattr(self, "recovery_store", None) is None or not getattr(
            session, "recovery_saved", False
        ):
            return
        try:
            self.recovery_store.delete(session.recovery_id)
            self._refresh_recoveries()
        except Exception:
            # The output was already handled successfully. Leave the journal intact.
            logger.warning("completed_recovery_cleanup_failed", exc_info=True)

    def _setup_recovery(self):
        self.recovery_store = None
        try:
            self.recovery_store = DictationRecoveryStore(
                Path(self.history.db_path).with_name("dictation-recovery.db")
            )
        except Exception:
            logger.exception("recovery_store_unavailable")
            self.main_window.home_page.set_notice(
                "Recording recovery is unavailable. Check that Rota can write to its data folder."
            )
        panel = self.main_window.history_page.recovery_panel
        panel.retry_requested.connect(self._retry_recovery)
        panel.delete_requested.connect(self._delete_recovery)
        self._refresh_recoveries()

    def _refresh_recoveries(self):
        if self.recovery_store is None:
            return
        try:
            busy = self._processor_thread is not None and self._processor_thread.isRunning()
            self.main_window.history_page.set_recoveries(
                self.recovery_store.list_entries(), busy=busy
            )
        except Exception:
            logger.exception("recovery_list_failed")
            self.show_toast("Couldn't read saved recordings. Try opening Rota again.", warning=True)

    @Slot(str)
    def _retry_recovery(self, record_id):
        if getattr(self, "_exit_pending", False):
            return
        if self.recovery_store is None:
            return
        if self.state not in (RecordingState.IDLE, RecordingState.SUCCESS):
            self.show_toast("Finish your current dictation first.")
            return
        if self._processor_thread is not None and self._processor_thread.isRunning():
            self.show_toast("Processing is still finishing. Try again in a moment.")
            return
        if self.transcriber is None:
            self.show_toast("Dictation is not ready yet. Check Settings, then retry.")
            return
        session = None
        try:
            entry = next(e for e in self.recovery_store.list_entries() if e["id"] == record_id)
            if entry["status"] == "ready":
                return
            metadata = self.recovery_store.metadata(record_id)
            session = RecordingSession(id=str(uuid.uuid4()))
            session.app_context = SimpleNamespace(**metadata["app_context"])
            session.field_text = metadata.get("field_text", "")
            session.writing_mode = metadata.get("writing_mode")
            session.ai_provider = metadata.get("ai_provider")
            session.recovery_id = record_id
            session.recovery_saved = True
            session.mark_processing()
            processor = ProcessorThread(
                session,
                self.transcriber,
                self.ai_processor if metadata.get("ai_enabled") else None,
                recovery_store=self.recovery_store,
                retry_id=record_id,
                inference_process=getattr(self, "_inference_process", None),
            )
            self._sessions[session.id] = session
            self._processor_thread = processor
            self._processing_session_id = session.id
            processor.completed.connect(
                self._on_recovery_completed, Qt.ConnectionType.QueuedConnection
            )
            processor.error.connect(self.on_processing_error, Qt.ConnectionType.QueuedConnection)
            processor.finished.connect(
                lambda: self._recovery_worker_finished(session.id),
                Qt.ConnectionType.QueuedConnection,
            )
            if self.state == RecordingState.SUCCESS:
                self._set_state(RecordingState.IDLE, "retry saved recording")
            self._set_state(RecordingState.PROCESSING, "retry saved recording", session.id)
            self.overlay.set_state(PillState.PROCESSING)
            self.overlay.show_overlay()
            duration = float(metadata.get("duration_seconds", 150))
            self._processing_timeout_timer.start(max(30000, min(int(duration * 2000), 300000)))
            processor.start()
            self._refresh_recoveries()
        except Exception:
            logger.exception("recovery_start_failed")
            if session is not None:
                self._sessions.pop(session.id, None)
                self._set_state(RecordingState.IDLE, "recovery could not start", session.id)
                self._clear_processor_refs(session.id)
                self.overlay.set_state(PillState.IDLE)
                self._refresh_recoveries()
            self.show_toast(
                "Couldn't retry this recording. Your saved recording is unchanged.", warning=True
            )

    def _recovery_worker_finished(self, session_id):
        self._cleanup_processor_thread(session_id)
        self._refresh_recoveries()

    @Slot(str, str, bool, str, float, float, bool, str)
    def _on_recovery_completed(
        self, raw, cleaned, is_prompt, session_id, asr_s, ai_s, ai_failed, backend
    ):
        if session_id != self._processing_session_id:
            return
        # Worker committed the complete result. Keep it until the user deletes it.
        # No injection and no history append: repeated recovery cannot duplicate a paste.
        self._sessions.pop(session_id, None)
        self._set_state(RecordingState.IDLE, "recovery ready to copy", session_id)
        self._clear_processor_refs(session_id)
        self.overlay.set_state(PillState.IDLE)
        self._refresh_recoveries()
        self.show_toast("Recovered. Open Saved recordings in History to copy your words.")

    @Slot(str)
    def _delete_recovery(self, record_id):
        if self._processor_thread is not None and self._processor_thread.isRunning():
            self.show_toast("Wait until processing finishes before deleting a recording.")
            return
        answer = QMessageBox.question(
            self.main_window,
            "Delete saved recording?",
            "This deletes the saved audio and recovered words from Rota.",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Discard:
            return
        try:
            self.recovery_store.delete(record_id)
            self._refresh_recoveries()
        except Exception:
            logger.exception("recovery_delete_failed")
            self.show_toast("Couldn't delete the recording. Try again.", warning=True)
