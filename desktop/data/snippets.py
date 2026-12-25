"""
Enhanced snippets store — WisprFlow-grade voice-triggered text expansion.

Say a trigger phrase → inserts the full expansion text where your cursor is.

Enhancements over basic version:
  - Variable/placeholder support: {{date}}, {{time}}, {{clipboard}}, {{cursor}}
  - Up to 60-char trigger phrases, 4000-char expansions (WisprFlow parity)
  - Fuzzy matching for close-enough spoken triggers
  - Import/export for snippet sharing

Storage: %APPDATA%/RotaAI/snippets.json (Windows),
%XDG_DATA_HOME%/rota-ai/snippets.json (Linux),
~/Library/Application Support/RotaAI/snippets.json (macOS)
Format: {"key_phrase": "expanded text with {{variables}}", ...}

Key phrases are matched case-insensitively against transcribed text.
If the full text equals a key phrase (or is a close fuzzy match), it expands.
"""

import json
import os
import re
import sys
from datetime import datetime

from utils.log import get_logger

logger = get_logger(__name__)

# Maximum allowed lengths (WisprFlow parity)
_MAX_TRIGGER_LEN = 60
_MAX_EXPANSION_LEN = 4000

# Variable patterns: {{variable_name}}
_VARIABLE_PATTERN = re.compile(r"\{\{(\w+)\}\}")

# Built-in variables that auto-resolve at expansion time
_BUILTIN_VARIABLES = {
    "date": lambda: datetime.now().strftime("%Y-%m-%d"),
    "time": lambda: datetime.now().strftime("%H:%M"),
    "datetime": lambda: datetime.now().strftime("%Y-%m-%d %H:%M"),
    "today": lambda: datetime.now().strftime("%A, %B %d, %Y"),
    "day": lambda: datetime.now().strftime("%A"),
    "month": lambda: datetime.now().strftime("%B"),
    "year": lambda: str(datetime.now().year),
    "timestamp": lambda: datetime.now().isoformat(),
}


# Special constants
_DISABLED_META_KEY = "__disabled__"
_CURSOR_MARKER = "__CURSOR_MARKER__"
_MAX_NEST_DEPTH = 3


def _get_clipboard_text() -> str:
    """Read current clipboard text content. Never raises."""
    try:
        import pyperclip

        return pyperclip.paste() or ""
    except Exception:
        # Fallback: try xclip/xsel on Linux
        try:
            import subprocess

            for cmd in (
                ["xclip", "-selection", "clipboard", "-o"],
                ["xsel", "--clipboard", "--output"],
            ):
                try:
                    result = subprocess.run(cmd, capture_output=True, timeout=2)
                    if result.returncode == 0:
                        return result.stdout.decode("utf-8", errors="replace")
                except Exception:
                    continue
        except Exception:
            pass
        return ""


def _levenshtein_distance(s1: str, s2: str) -> int:
    """Calculate the Levenshtein distance between two strings."""
    if len(s1) < len(s2):
        return _levenshtein_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)

    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row

    return previous_row[-1]


def _fuzzy_match(spoken: str, trigger: str, threshold: float = 0.85) -> bool:
    """
    Check if the spoken text is a close-enough fuzzy match to the trigger phrase.

    Uses character-level Levenshtein distance for highly precise matching of
    slight spelling or speech recognition differences.
    """
    if not spoken or not trigger:
        return False

    # Exact match first (fast path)
    if spoken == trigger:
        return True

    dist = _levenshtein_distance(spoken, trigger)
    max_len = max(len(spoken), len(trigger))
    similarity = 1.0 - (dist / max_len)

    return similarity >= threshold


def _resolve_variables(
    text: str, snippets_manager: "SnippetsManager | None" = None, _depth: int = 0
) -> str:
    """
    Replace {{variable}} placeholders with their actual values.

    Built-in variables:
      {{date}}      → 2026-05-20
      {{time}}      → 17:43
      {{datetime}}  → 2026-05-20 17:43
      {{today}}     → Tuesday, May 20, 2026
      {{day}}       → Tuesday
      {{month}}     → May
      {{year}}      → 2026
      {{timestamp}} → ISO timestamp
      {{clipboard}} → current clipboard content
      {{cursor}}    → __CURSOR_MARKER__ (injector splits here)

    Nested expansion: if a snippet value contains {{other_snippet}}, it
    recursively resolves up to _MAX_NEST_DEPTH levels deep.
    """

    def _replace(match):
        var_name = match.group(1).lower()

        # Check built-in variables
        if var_name in _BUILTIN_VARIABLES:
            return _BUILTIN_VARIABLES[var_name]()

        # Special: clipboard
        if var_name == "clipboard":
            return _get_clipboard_text()

        # Special: cursor marker — injector splits text here
        if var_name == "cursor":
            return _CURSOR_MARKER

        # Nested snippet expansion (max depth 3)
        if snippets_manager and _depth < _MAX_NEST_DEPTH:
            nested = snippets_manager.all().get(var_name)
            if nested is not None:
                return _resolve_variables(nested, snippets_manager, _depth + 1)

        # Unknown variable — preserve as-is
        return match.group(0)

    return _VARIABLE_PATTERN.sub(_replace, text)


class SnippetsManager:
    """WisprFlow-grade voice-triggered text expansion with variable support."""

    def __init__(self, snippets_path=None):
        if snippets_path is None:
            if sys.platform == "darwin":
                appdata_dir = os.path.join(
                    os.path.expanduser("~/Library/Application Support"), "RotaAI"
                )
            elif sys.platform.startswith("linux"):
                xdg_data = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
                appdata_dir = os.path.join(xdg_data, "rota-ai")
            else:
                appdata_dir = os.path.join(os.environ.get("APPDATA", "."), "RotaAI")
            os.makedirs(appdata_dir, exist_ok=True)
            snippets_path = os.path.join(appdata_dir, "snippets.json")
        self._path = snippets_path
        self._snippets: dict[str, str] = {}
        self._categories: dict[str, str] = {}  # trigger → category name
        self._disabled: set[str] = set()
        self._load()

    def _load(self):
        if os.path.exists(self._path):
            try:
                with open(self._path, encoding="utf-8") as f:
                    data = json.load(f)
                self._disabled = set(data.pop(_DISABLED_META_KEY, []))
                self._categories = data.pop("__categories__", {})
                self._snippets = data
            except Exception:
                logger.exception("snippets_load_failed path=%s", self._path)
                self._snippets = {}
                self._disabled = set()

        # Populate premium default snippets if empty and not in test environment
        import sys

        if not self._snippets and "pytest" not in sys.modules and "unittest" not in sys.modules:
            self._snippets = {
                "email signature": "Best regards,\n\nJohn Doe\nSenior Developer\n{{date}}",
                "meeting link": "Here is the link for our meeting: https://meet.google.com/abc-defg-hij",
                "thank you": "Thank you so much for your quick response! I will take a look and get back to you shortly.",
                "current date": "Today is {{today}}.",
                "clipboard paste": "Here is what I copied:\n\n{{clipboard}}",
            }
            self._save()

    def _save(self):
        try:
            with open(self._path, "w", encoding="utf-8") as f:
                data = dict(self._snippets)
                if self._categories:
                    data["__categories__"] = dict(self._categories)
                if self._disabled:
                    data[_DISABLED_META_KEY] = sorted(self._disabled)
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception:
            logger.exception("snippets_save_failed path=%s", self._path)

    def expand(self, text: str) -> str | None:
        """
        Return expanded text if `text` matches a snippet trigger, else None.

        Matching strategy:
        1. Exact case-insensitive match (fast)
        2. Fuzzy match with 85% word-level similarity (handles speech errors)
        3. Inline expansion of spoken trigger phrases inside a larger sentence (Wispr Flow parity)

        Variables in the expansion are resolved at expansion time.
        Supports nested snippets: {{other_trigger}} in expansion values.
        Supports cursor placement: {{cursor}} marks where cursor lands after injection.
        """
        if not text:
            return None

        # User-entered corrections are literal. Never fuzzy-match a name or
        # run replacements a second time over already corrected words.
        corrections = {
            key.casefold(): self._snippets[key]
            for key, category in self._categories.items()
            if key
            and key in self._snippets
            and key not in self._disabled
            and category.casefold() == "corrections"
        }
        corrected = False
        if corrections:
            keys = "|".join(map(re.escape, sorted(corrections, key=len, reverse=True)))
            text, count = re.subn(
                rf"(?<!\w)(?:{keys})(?!\w)",
                lambda match: corrections.get(match[0].casefold(), match[0]),
                text,
                flags=re.I,
            )
            corrected = count > 0

        normalized = text.strip().lower()

        # Strategy 1: Exact match (fast path)
        for key, value in self._snippets.items():
            if key in self._disabled or key.casefold() in corrections:
                continue
            if normalized == key.lower():
                logger.info("snippet_expanded trigger=%s method=exact", key)
                return _resolve_variables(value, self, _depth=0)

        # Strategy 2: Fuzzy match (handles speech recognition errors)
        for key, value in self._snippets.items():
            if key in self._disabled or key.casefold() in corrections:
                continue
            if _fuzzy_match(normalized, key.lower()):
                logger.info("snippet_expanded trigger=%s method=fuzzy", key)
                return _resolve_variables(value, self, _depth=0)

        # Strategy 3: Inline expansion within a larger sentence (Wispr Flow parity)
        sorted_triggers = sorted(
            (
                k
                for k in self._snippets
                if k not in self._disabled and k.casefold() not in corrections
            ),
            key=len,
            reverse=True,
        )
        expanded_text = text
        expanded_any = False

        for key in sorted_triggers:
            if not key:
                continue

            escaped_key = re.escape(key)
            pattern = re.compile(rf"\b{escaped_key}\b", re.IGNORECASE)

            if pattern.search(expanded_text):
                resolved_value = _resolve_variables(self._snippets[key], self, _depth=0)
                expanded_text = pattern.sub(resolved_value, expanded_text)
                expanded_any = True
                logger.info("snippet_expanded_inline trigger=%s", key)

        if expanded_any or corrected:
            return expanded_text

        return None

    def set(self, key: str, value: str, category: str = "") -> tuple[bool, str]:
        """
        Add or update a snippet.

        Returns (success, message) tuple.
        Validates trigger phrase and expansion length limits.
        """
        key = key.strip()
        value = value.strip() if value else ""

        if not key:
            return False, "Trigger phrase cannot be empty"

        if len(key) > _MAX_TRIGGER_LEN:
            return False, f"Trigger phrase too long (max {_MAX_TRIGGER_LEN} chars)"

        if len(value) > _MAX_EXPANSION_LEN:
            return False, f"Expansion text too long (max {_MAX_EXPANSION_LEN} chars)"

        self._snippets[key] = value
        if category:
            self._categories[key] = category
        elif key in self._categories:
            del self._categories[key]
        self._save()
        logger.info(
            "snippet_saved trigger=%s len=%d category=%s", key, len(value), category or "none"
        )
        return True, "Snippet saved"

    def delete(self, key: str) -> bool:
        """Remove a snippet. Returns True if it existed."""
        if key in self._snippets:
            del self._snippets[key]
            self._disabled.discard(key)
            self._save()
            return True
        return False

    def is_enabled(self, key: str) -> bool:
        return key not in self._disabled

    def enable(self, key: str) -> None:
        self._disabled.discard(key)
        self._save()

    def disable(self, key: str) -> None:
        if key in self._snippets:
            self._disabled.add(key)
            self._save()

    def toggle(self, key: str) -> bool:
        """Toggle enabled state. Returns new enabled state."""
        if key in self._disabled:
            self._disabled.discard(key)
            self._save()
            return True
        self._disabled.add(key)
        self._save()
        return False

    def all(self) -> dict[str, str]:
        """Return all snippets as a dict of trigger → expansion."""
        return dict(self._snippets)

    def all_with_status(self) -> dict[str, tuple[str, bool]]:
        """Return {trigger: (expansion, enabled)}."""
        return {k: (v, k not in self._disabled) for k, v in self._snippets.items()}

    def all_categorized(self) -> dict[str, list[tuple[str, str, bool]]]:
        """
        Return snippets grouped by category.
        Returns {category_name: [(trigger, expansion, enabled), ...]}.
        Uncategorized snippets go under "Uncategorized".
        """
        result: dict[str, list[tuple[str, str, bool]]] = {}
        for trigger, expansion in self._snippets.items():
            cat = self._categories.get(trigger, "Uncategorized")
            enabled = trigger not in self._disabled
            result.setdefault(cat, []).append((trigger, expansion, enabled))
        return result

    def get_category(self, key: str) -> str:
        """Get the category for a snippet trigger."""
        return self._categories.get(key, "")

    def set_category(self, key: str, category: str) -> None:
        """Set the category for a snippet trigger."""
        if category:
            self._categories[key] = category
        elif key in self._categories:
            del self._categories[key]
        self._save()

    def all_categories(self) -> list[str]:
        """Return all unique category names, sorted."""
        cats = set(self._categories.values())
        cats.discard("")
        return sorted(cats)

    def get_snippets_by_category(self, category: str) -> dict[str, str]:
        """Return {trigger: expansion} for all snippets in a category."""
        return {
            k: v
            for k, v in self._snippets.items()
            if self._categories.get(k, "Uncategorized") == category
        }

    def count(self) -> int:
        """Return the number of snippets."""
        return len(self._snippets)

    def export_json(self) -> str:
        """Export all snippets as a JSON string for sharing."""
        return json.dumps(self._snippets, indent=2, ensure_ascii=False)

    def import_json(self, json_str: str) -> tuple[int, int]:
        """
        Import snippets from a JSON string. Merges with existing.
        Returns (imported_count, skipped_count).
        """
        try:
            data = json.loads(json_str)
            if not isinstance(data, dict):
                return 0, 0

            imported = 0
            skipped = 0
            for key, value in data.items():
                if isinstance(key, str) and isinstance(value, str):
                    ok, _ = self.set(key, value)
                    if ok:
                        imported += 1
                    else:
                        skipped += 1
                else:
                    skipped += 1

            return imported, skipped
        except json.JSONDecodeError:
            return 0, 0

    @staticmethod
    def available_variables() -> list[str]:
        """Return list of built-in variable names for the UI."""
        return list(_BUILTIN_VARIABLES.keys()) + ["clipboard", "cursor"]

    @staticmethod
    def cursor_marker() -> str:
        """Return the cursor marker string used for split injection."""
        return _CURSOR_MARKER
