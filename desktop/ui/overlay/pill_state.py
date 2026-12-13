from enum import Enum, auto


class PillState(Enum):
    """Pill overlay states following the state machine.

    States flow: IDLE → RECORDING → TRANSCRIBING → PROCESSING → DONE → IDLE
    This is a one-way cycle. No skipping states. No back transitions
    except the DONE → IDLE auto-dismiss.
    """

    IDLE = auto()
    RECORDING = auto()
    TRANSCRIBING = auto()
    PROCESSING = auto()
    DONE = auto()
    ERROR = auto()


class PillOutcome(Enum):
    """Explicit result categories; network/offline status must come from evidence."""

    INSERTED = "inserted"
    PASTE_SENT = "paste_sent"
    CANCELLED = "cancelled"
    NO_SPEECH = "no_speech"
    MIC_UNAVAILABLE = "mic_unavailable"
    PERMISSION_REQUIRED = "permission_required"
    OFFLINE = "offline"
    NETWORK_FAILURE = "network_failure"
    TRANSCRIPTION_FAILURE = "transcription_failure"
    INSERTION_FAILURE = "insertion_failure"


OUTCOME_PRESENTATION = {
    PillOutcome.INSERTED: ("Inserted", "Your transcript was inserted."),
    PillOutcome.PASTE_SENT: (
        "Sent",
        "Text sent to your app. If it did not appear, use Copy last dictation in the tray.",
    ),
    PillOutcome.CANCELLED: ("Cancelled", "Recording cancelled. Click Dictate to start again."),
    PillOutcome.NO_SPEECH: (
        "No speech detected",
        "No speech detected. Check your microphone in Hub and try again.",
    ),
    PillOutcome.MIC_UNAVAILABLE: (
        "Microphone unavailable",
        "Connect or select a microphone in Hub, then try again.",
    ),
    PillOutcome.PERMISSION_REQUIRED: (
        "Permission needed",
        "Open Hub to check microphone and accessibility permissions.",
    ),
    PillOutcome.OFFLINE: (
        "Offline - open Hub",
        "The service is offline. Open Hub to select an available transcription model.",
    ),
    PillOutcome.NETWORK_FAILURE: (
        "Connection failed",
        "The network request failed. Check your connection and open Hub to try again.",
    ),
    PillOutcome.TRANSCRIPTION_FAILURE: (
        "Could not transcribe",
        "Open Hub to check your microphone and transcription model, then try again.",
    ),
    PillOutcome.INSERTION_FAILURE: (
        "Couldn't paste · Copy",
        "Text did not paste. Click to copy your last dictation, then paste into your text field.",
    ),
}
