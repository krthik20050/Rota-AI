"""
Latency tracker — rolling average of pipeline timings.

Tracks the last N sessions and computes average ASR, LLM, and injection
times alongside measured stop-to-paste-attempt percentiles. A paste attempt
is not confirmation that the receiving application displayed the text.

Thread-safe (uses a lock since timings are updated from background thread
and read from the main thread for the debug window).
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass
class SessionTimings:
    """Timings for a single processing session."""

    recording_ms: float = 0.0
    transcription_ms: float = 0.0
    ai_ms: float = 0.0
    injection_ms: float = 0.0
    backend: str = ""
    timestamp: float = 0.0
    success: bool = True
    stop_to_paste_attempt_ms: float | None = None

    @property
    def total_ms(self) -> float:
        """Processing stage total; excludes capture and GUI queue/dispatch delays."""
        return self.transcription_ms + self.ai_ms + self.injection_ms

    @property
    def status_emoji(self) -> str:
        """Color-coded status based on total latency."""
        total = self.total_ms
        if total < 700:
            return "🟢"  # Stage total below 700 ms
        elif total < 1500:
            return "🟡"  # Acceptable but slow
        else:
            return "🔴"  # Too slow


class LatencyTracker:
    """Rolling average tracker for pipeline latency."""

    def __init__(self, window_size: int = 50):
        self._window_size = window_size
        self._sessions: deque[SessionTimings] = deque(maxlen=window_size)
        self._lock = threading.Lock()

    def record(self, timings: SessionTimings) -> None:
        """Record a session's timings. Thread-safe."""
        with self._lock:
            timings.timestamp = time.time()
            self._sessions.append(timings)

    def record_from_dict(self, timing_dict: dict, backend: str = "", success: bool = True) -> None:
        """Record timings from the _latest_timings dict format. Thread-safe."""

        def _parse_ms(key: str, default=0.0) -> float | None:
            val = timing_dict.get(key, default)
            if isinstance(val, str):
                val = val.replace(" ms", "").replace(",", "")
            try:
                parsed = float(val)
                return parsed if math.isfinite(parsed) and parsed >= 0 else default
            except (ValueError, TypeError):
                return default

        self.record(
            SessionTimings(
                recording_ms=_parse_ms("recording_ms"),
                transcription_ms=_parse_ms("transcription_ms"),
                ai_ms=_parse_ms("ai_ms"),
                injection_ms=_parse_ms("injection_ms"),
                backend=backend,
                success=success,
                stop_to_paste_attempt_ms=_parse_ms("stop_to_paste_attempt_ms", None),
            )
        )

    @property
    def average(self) -> SessionTimings:
        """Compute the rolling average across all tracked sessions."""
        with self._lock:
            n = len(self._sessions)
            if n == 0:
                return SessionTimings()

            avg = SessionTimings()
            for s in self._sessions:
                avg.recording_ms += s.recording_ms
                avg.transcription_ms += s.transcription_ms
                avg.ai_ms += s.ai_ms
                avg.injection_ms += s.injection_ms
                avg.success = avg.success and s.success

            avg.recording_ms /= n
            avg.transcription_ms /= n
            avg.ai_ms /= n
            avg.injection_ms /= n
            # Collect unique backends
            backends = {s.backend for s in self._sessions if s.backend}
            avg.backend = "+".join(sorted(backends))
            return avg

    @property
    def session_count(self) -> int:
        with self._lock:
            return len(self._sessions)

    @property
    def success_rate(self) -> float:
        """Percentage of successful sessions (0-100)."""
        with self._lock:
            n = len(self._sessions)
            if n == 0:
                return 100.0
            successes = sum(1 for s in self._sessions if s.success)
            return (successes / n) * 100.0

    @property
    def paste_attempt_percentiles(self) -> dict[str, float | int | None]:
        """Linear-interpolated percentiles of available samples in the rolling window.

        Missing, negative, and non-finite values are excluded. A measured zero
        remains a sample; an empty window has no percentile, not zero latency.
        """
        with self._lock:
            samples = sorted(
                value
                for session in self._sessions
                if (value := session.stop_to_paste_attempt_ms) is not None
                and math.isfinite(value)
                and value >= 0
            )

        def percentile(fraction):
            if not samples:
                return None
            rank = (len(samples) - 1) * fraction
            lower = int(rank)
            upper = min(lower + 1, len(samples) - 1)
            return samples[lower] + (samples[upper] - samples[lower]) * (rank - lower)

        return {"count": len(samples), "p50_ms": percentile(0.5), "p95_ms": percentile(0.95)}

    def summary(self) -> str:
        """Return measured timings for the debug window, without receipt claims."""
        avg = self.average
        percentiles = self.paste_attempt_percentiles
        lines = [
            f"PROCESSING STAGES (last {self.session_count} sessions): {avg.total_ms:.0f}ms",
            f"   ASR: {avg.transcription_ms:.0f}ms  |  "
            f"LLM: {avg.ai_ms:.0f}ms  |  Inject: {avg.injection_ms:.0f}ms",
        ]
        if percentiles["count"]:
            lines.append(
                f"Stop → paste attempt ({percentiles['count']} samples): "
                f"p50 {percentiles['p50_ms']:.0f}ms | p95 {percentiles['p95_ms']:.0f}ms"
            )
        else:
            lines.append("Stop → paste attempt: no samples")
        lines.append("   Attempt only; target receipt is not verified.")
        if avg.backend:
            lines.append(f"   Backend: {avg.backend}")
        lines.append(f"   No reported error: {self.success_rate:.0f}%")
        return "\n".join(lines)

    def latest(self) -> SessionTimings | None:
        """Return the most recent session timing."""
        with self._lock:
            if self._sessions:
                return self._sessions[-1]
            return None
