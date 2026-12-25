import re

import structlog

from ai.prompts import _BASE_SYSTEM_PROMPT, _CONTEXT_RULES, _MODE_PROMPTS, _SECURITY_BLOCK

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Spoken punctuation pre-processor (applied BEFORE LLM call)
# ---------------------------------------------------------------------------

_SPOKEN_PUNCTUATION = [
    (re.compile(r"\b(?:full stop|period)\b", re.I), "."),
    (re.compile(r"\bcomma\b", re.I), ","),
    (re.compile(r"\b(?:question mark)\b", re.I), "?"),
    (re.compile(r"\b(?:exclamation mark|exclamation point)\b", re.I), "!"),
    (re.compile(r"\b(?:new paragraph|next paragraph)\b", re.I), "\n\n"),
    (re.compile(r"\b(?:new line|next line)\b", re.I), "\n"),
    (re.compile(r"\b(?:open parenthesis|left parenthesis|open paren)\b", re.I), "("),
    (re.compile(r"\b(?:close parenthesis|right parenthesis|close paren)\b", re.I), ")"),
    (re.compile(r"\bcolon\b", re.I), ":"),
    (re.compile(r"\bsemicolon\b", re.I), ";"),
    (re.compile(r"\b(?:hyphen|dash)\b", re.I), "-"),
    (re.compile(r"\b(?:open quote|open quotes)\b", re.I), '"'),
    (re.compile(r"\b(?:close quote|close quotes|end quote)\b", re.I), '"'),
]

# Filler words for rule-based fallback
_FILLERS = re.compile(
    r"\b(um+|uh+|hmm+|ah+)\b,?\s*",
    re.IGNORECASE,
)
_MULTI_SPACE = re.compile(r" {2,}")

# ---------------------------------------------------------------------------
# Output sanitizer — catches LLM misbehavior (code blocks, markdown, etc.)
# ---------------------------------------------------------------------------

# Patterns that indicate the LLM generated code or markdown instead of cleaning text
_CODE_BLOCK_PATTERN = re.compile(r"```[\s\S]*?```", re.MULTILINE)
_MARKDOWN_HEADER = re.compile(r"^#{1,6}\s", re.MULTILINE)
_MARKDOWN_BOLD = re.compile(r"\*\*(.+?)\*\*")
_MARKDOWN_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_NUMBERED_LIST = re.compile(r"^\d+\.\s+\*?\*?", re.MULTILINE)
_BULLET_LIST = re.compile(r"^[\-\*]\s+", re.MULTILINE)
_PREAMBLE_PATTERNS = [
    re.compile(
        r"^Here(?:'s| is)\s+(?:the\s+)?(?:cleaned\s+|polished\s+|updated\s+|formatted\s+)?(?:and\s+)?(?:formatted\s+|polished\s+)?(?:text|version|output)\s*[:.]?\s*",
        re.IGNORECASE,
    ),
    re.compile(r"^(?:Sure|Of course|Certainly)[!,.]?\s*", re.IGNORECASE),
    re.compile(
        r"^I(?:'ve| have)\s+(?:cleaned|processed|updated|polished)\s+(?:the\s+)?(?:text|version|output)?\s*[:.]?\s*",
        re.IGNORECASE,
    ),
    re.compile(
        r"^The\s+(?:cleaned|polished|updated|formatted)\s+(?:text|version|output)\s*[:.]\s*",
        re.IGNORECASE,
    ),
]


def _preprocess_spoken_punctuation(text: str) -> str:
    """Convert explicitly spoken punctuation words into actual characters."""
    for pattern, replacement in _SPOKEN_PUNCTUATION:
        text = pattern.sub(replacement, text)
    # Clean up spacing around injected punctuation
    text = re.sub(r"\s+([.,?!;:)\"])", r"\1", text)
    text = re.sub(r'([\(\""])\s+', r"\1", text)
    return text.strip()


def _sanitize_llm_output(result: str, original: str) -> str:
    """
    Post-process LLM output to strip code blocks, markdown, and preambles.

    Safety net for when the AI ignores anti-hallucination rules and generates
    code, markdown formatting, or treats the input as an instruction.

    If the output is wildly different from the input (e.g., the AI generated
    a full code file), falls back to rule-based cleaning of the original.
    """
    if not result:
        return result

    # Strip triple-quotes, trailing notes, and LLM preambles iteratively/recursively
    while True:
        prev_result = result
        result = result.strip()

        # Strip triple-quotes if the model returned them
        if result.startswith('"""') and result.endswith('"""'):
            result = result[3:-3].strip()
        elif result.startswith("'''") and result.endswith("'''"):
            result = result[3:-3].strip()

        # Strip any trailing notes or explanations
        result = re.sub(r"(?i)\n*Note:\s*.*$", "", result, flags=re.DOTALL).strip()
        result = re.sub(r"(?i)\n*Explanation:\s*.*$", "", result, flags=re.DOTALL).strip()

        # Strip LLM preambles ("Here's the cleaned text:", "Sure!", etc.)
        for pattern in _PREAMBLE_PATTERNS:
            result = pattern.sub("", result, count=1).strip()

        if result == prev_result:
            break

    # Check if output contains code blocks — if so, the AI generated code
    if _CODE_BLOCK_PATTERN.search(result):
        logger.warning("sanitizer_stripped_code_blocks")
        # If the MAJORITY of the output is inside code blocks, reject entirely
        without_code = _CODE_BLOCK_PATTERN.sub("", result).strip()
        if len(without_code) < len(original) * 0.3:
            # Almost all output was code — LLM hallucinated, use rule-based
            return _rule_based_clean(original)
        result = without_code

    # Strip markdown headers (## Title, # Header, etc.)
    if _MARKDOWN_HEADER.search(result):
        result = _MARKDOWN_HEADER.sub("", result)

    # Strip bold markdown (**text** → text)
    result = _MARKDOWN_BOLD.sub(r"\1", result)

    # NOTE: Do NOT strip numbered list (1. 2. 3.) or bullet (• ) markers here.
    # The smart-structure rules in _BASE_SYSTEM_PROMPT explicitly produce these
    # formats when the content warrants them. Stripping them would destroy valid output.
    # The _NUMBERED_LIST / _BULLET_LIST patterns are kept as utilities for other callers
    # but must NOT be applied to clean LLM output.

    # Sanity check: if the cleaned output is 3x longer than input, the AI
    # likely generated new content. Fall back to rule-based clean.
    if len(result) > len(original) * 3 and len(original) > 20:
        logger.warning("sanitizer_output_too_long", input_len=len(original), output_len=len(result))
        return _rule_based_clean(original)

    return result.strip()


_ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth")
_INLINE_ORDINAL_RE = re.compile(
    r"^\s*First(?:ly)?[,:\s]+(?P<p1>[^.!?\n]+?)[.,;]?\s+"
    r"Second(?:ly)?[,:\s]+(?P<p2>[^.!?\n]+?)"
    r"(?:[.,;]?\s+Third(?:ly)?[,:\s]+(?P<p3>[^.!?\n]+?))?"
    r"(?:[.,;]?\s+Fourth(?:ly)?[,:\s]+(?P<p4>[^.!?\n]+?))?"
    r"(?:[.,;]?\s+Fifth(?:ly)?[,:\s]+(?P<p5>[^.!?\n]+?))?"
    r"\s*\.?\s*$",
    re.I,
)
_LIST_INTRO_RE = re.compile(
    r"([^.!?\n]*?\b(?:"
    r"(?:these|the following|some|several|\d+|two|three|four|five|six)\s+"
    r"(?:things|items|tasks|steps|requirements|groceries|gifts|points|supplies|ingredients)"
    r"|(?:things|items|tasks|groceries|gifts|supplies)\s+(?:that\s+)?(?:i|we|you)\s+(?:need|have|want)\s+to\s+\w+"
    r"|shopping list|grocery list|packing list|to[- ]?do list"
    r")\b[^,:.!?\n]*)"
    r"(?:[,:.]\s+|\s+(?=(?:a |an |the |some |\d+ )\w+[^.!?\n]*,))([^.!?\n]+)\.?",
    re.I,
)


_REQUEST_LIST_RE = re.compile(
    r"^([^.!?\n]*?\b(?:please (?:pack|buy|bring)|(?:i|we) need to (?:pack|buy|bring)|"
    r"(?:shopping|packing|grocery) list includes))\s+([^.!?\n]+)\.?$",
    re.I,
)


def _format_explicit_list(text: str) -> str:
    """Format clear enumerations without inventing items from an introduction."""
    lines = [line.rstrip() for line in text.splitlines()]
    if 2 <= len(lines) <= len(_ORDINALS):
        items = []
        matched_all = True
        for index, (line, ordinal) in enumerate(zip(lines, _ORDINALS, strict=False), 1):
            match = re.fullmatch(rf"(?:{index}[.)]|[•*-])\s+{ordinal}(?:ly)?,?\s+(.+)", line, re.I)
            if not match:
                matched_all = False
                break
            item = match[1].rstrip(",;")
            items.append(f"{index}. {item[:1].upper()}{item[1:]}")
        if matched_all:
            return "\n".join(items)
    if "\n" in text:
        return text
    ord_match = _INLINE_ORDINAL_RE.match(text)
    if ord_match:
        steps = [ord_match.group(f"p{i}") for i in range(1, 6) if ord_match.group(f"p{i}")]
        if len(steps) >= 2:
            formatted = []
            for idx, step in enumerate(steps, 1):
                cleaned = step.strip().rstrip(",;")
                if not cleaned.endswith((".", "!", "?")):
                    cleaned += "."
                formatted.append(f"{idx}. {cleaned[:1].upper()}{cleaned[1:]}")
            return "\n".join(formatted)
    # Recognize a list at the beginning without swallowing a follow-up request.
    match = _LIST_INTRO_RE.fullmatch(text) or _REQUEST_LIST_RE.fullmatch(text)
    if not match:
        for gap in list(re.finditer(r"(?<=\.) +(?=[A-Z])", text))[:2]:
            prefix = text[: gap.start()]
            if _LIST_INTRO_RE.fullmatch(prefix) or _REQUEST_LIST_RE.fullmatch(prefix):
                formatted = _format_explicit_list(prefix)
                if formatted != prefix:
                    return formatted + "\n\n" + text[gap.end() :]
        return text
    intro, body = match.groups()
    # Only split a conjunction at the final item boundary. Keep compound
    # names like "salt and pepper" intact elsewhere in the list.
    items = re.split(r"[,;]\s+", body)
    if len(items) < 2 or any(not part.strip() for part in items):
        return text
    if re.match(r"and\s+", items[-1], re.I):
        items[-1] = re.sub(r"^and\s+", "", items[-1], flags=re.I)
    elif len(re.findall(r"\band\b", items[-1], re.I)) == 1:
        items[-1:] = re.split(r"\s+and\s+", items[-1], flags=re.I)
    if len(items) < 3:
        return text
    if re.search(r"\b(?:bring|pack)\s*$", intro, re.I):
        shared = re.search(
            r"\s+((?:to|for) the (?:meeting|workshop|trip|event)(?: tomorrow| today| tonight)?)$",
            items[-1],
            re.I,
        )
        if shared:
            intro = intro.strip() + " the following " + shared[1]
            items[-1] = items[-1][: shared.start()]
    return intro.strip() + ":\n" + "\n".join("• " + item.strip() for item in items)


_TOPIC_START = re.compile(
    r"(?:on (?:a separate|another|a different) (?:note|topic)|separately|meanwhile|"
    r"moving on|as for|regarding|one more thing|in other news|finally|another issue)\b",
    re.I,
)


def _paragraphs(text: str) -> str:
    """Break dense prose only at sentence boundaries, preserving words and lists."""

    def split_block(block):
        long_block = len(block.split()) >= 80
        if re.match(r"\s*(?:[•*-]|\d+[.)])\s", block):
            return block
        breaks = []
        start = 0
        for gap in re.finditer(r'(?<=[.!?।]) +(?=[A-Z0-9"“\u0900-\u0dff])', block):
            if re.search(
                r"\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|[A-Z]|e\.g|i\.e)\.$",
                block[max(0, gap.start() - 8) : gap.start()],
            ):
                continue
            words = len(block[start : gap.start()].split())
            topic = _TOPIC_START.match(block, gap.end())
            # Prefer an explicit topic change over a nearby length-based break.
            upcoming = block[gap.end() : gap.end() + 130]
            next_topic = any(
                _TOPIC_START.match(upcoming, m.end()) for m in re.finditer(r"[.!?] +", upcoming)
            )
            if (long_block and words >= 40 and not next_topic or topic and words >= 15) and len(
                block[gap.end() :].split(None, 12)
            ) >= 12:
                breaks.append(block[start : gap.start()])
                start = gap.end()
        return "\n\n".join([*breaks, block[start:]])

    return "\n".join(split_block(line) for line in text.split("\n"))


def format_dictation(text: str, category: str = "other") -> str:
    """Add structure at explicit boundaries. Keep existing lists and code intact."""
    if category == "terminal" or not text or "```" in text:
        return text
    if category == "email":
        text = re.sub(
            r"^((?:Hi|Hello|Dear|Hey) [\w'’-]+,) +(\w)",
            lambda m: m[1] + "\n\n" + m[2].upper(),
            text,
            count=1,
            flags=re.I,
        )
        text = re.sub(
            r"(?<=[.!?]) +(Thanks|Thank you|Regards|Best regards), +([\w'’-]+(?: [\w'’-]+)?)$",
            r"\n\n\1,\n\2",
            text,
            flags=re.I,
        )

    def layout(line):
        if not line or re.match(r"^\s*(?:[•*-]|\d+[.)])\s", line):
            return line
        sentences = re.split(
            r"(?<=[.!?]) +(?=(?:Please (?:buy|pack|bring)|(?:I|We) need to (?:buy|pack|bring)|(?:My |The )?(?:shopping|grocery|packing) list)\b)",
            line,
            flags=re.I,
        )
        if len(sentences) == 1:
            return _format_explicit_list(line)
        chunks = [_format_explicit_list(sentences[0])]
        for sentence in sentences[1:]:
            head, gap, tail = sentence.partition(". ")
            formatted = _format_explicit_list(head + ("." if gap else ""))
            if "• " in formatted:
                chunks.append(formatted + ("\n\n" + tail if tail else ""))
            else:
                chunks.append(_format_explicit_list(sentence))
        return "\n\n".join(chunks)

    return _paragraphs("\n".join(layout(line) for line in text.split("\n")))


def _is_too_different(candidate: str, original: str) -> bool:
    """
    Detect true AI hallucinations — only reject if the output is clearly wrong.

    WHAT we catch:
      - Empty or near-empty output (AI returned nothing)
      - Output 5x longer than input (AI generated new content)
      - Zero word overlap AND output is tiny (AI swapped topic entirely)
      - Huge input reduced to very few words (AI summarized/deleted content)
    WHAT we ALLOW:
      - Normal rephrasing, restructuring, punctuation additions
      - Adding articles/prepositions the speaker skipped
      - Changing sentence order for flow
      - Splitting/merging sentences
    WHY: LLMs legitimately rewrite speech significantly. The old strict
    thresholds (15% coverage, 85% new-word ratio) were rejecting good AI
    cleanup from the 8b fallback model, forcing rule-based fallback.
    """
    if not candidate or not original:
        return False

    # Reject translations or summaries that erase a substantial passage.
    for script in (
        r"[\u0900-\u097f]",
        r"[\u0980-\u09ff]",
        r"[\u0a00-\u0a7f]",
        r"[\u0a80-\u0aff]",
        r"[\u0b80-\u0bff]",
        r"[\u0c00-\u0c7f]",
        r"[\u0c80-\u0cff]",
        r"[\u0d00-\u0d7f]",
    ):
        if len(re.findall(script, original)) >= 6 and not re.search(script, candidate):
            return True
    if len(original.split()) >= 60 and len(candidate.split()) < len(original.split()) * 0.55:
        return True

    candidate_words = set(re.findall(r"[A-Za-z0-9]+", candidate.lower()))
    original_words = set(re.findall(r"[A-Za-z0-9]+", original.lower()))
    overlap_count = len(candidate_words & original_words)

    # Count total words (not unique) for length-based guards
    original_word_count = len(re.findall(r"[A-Za-z0-9]+", original))
    candidate_word_count = len(re.findall(r"[A-Za-z0-9]+", candidate))

    # Guard 1: Output is drastically longer (5x) — AI likely hallucinated new content
    if len(candidate) > len(original) * 5 and len(original) > 20:
        return True

    # Guard 2: Zero word overlap AND very short output — completely different topic
    if overlap_count == 0 and candidate_word_count <= 3 and original_word_count > 5:
        return True

    # Guard 3: Tiny output when long input — AI summarized/deleted user's content
    if original_word_count >= 10 and candidate_word_count < 3:
        return True

    return False


def _rule_based_clean(text: str) -> str:
    """Fallback cleanup using regex — no API calls needed."""
    text = text.strip()
    if not text:
        return text

    # Apply spoken punctuation conversion
    text = _preprocess_spoken_punctuation(text)

    text = _FILLERS.sub("", text)
    text = _MULTI_SPACE.sub(" ", text).strip()

    if not text:
        return text

    sentences = re.split(r"(?<=[.!?]) +", text)
    sentences = [s[:1].upper() + s[1:] if s else s for s in sentences]
    text = " ".join(sentences)
    text = text[:1].upper() + text[1:]

    if len(text.split()) > 3 and text[-1] not in ".!?।؟。！？":
        text += "."

    return text


# Map categories that don't have explicit _CONTEXT_RULES keys
_CATEGORY_CONTEXT_MAP: dict[str, str] = {
    "office": "document",
    "notes": "document",
    "media": "other",
}


def _build_dynamic_prompt(
    writing_mode: str,
    app_context=None,
    field_text: str = "",
    personal_terms: list[str] | None = None,
    style_preferences: str = "",
    compact: bool = False,
) -> str:
    """
    Build a context-aware system prompt dynamically for each dictation.

    This is the key differentiator vs generic prompts — WisprFlow's secret sauce
    is that the LLM knows WHERE the user is typing and adapts formatting accordingly.
    """
    # For non-clean modes, use the dedicated mode prompt (already self-contained)
    mode_prompt = _MODE_PROMPTS.get(writing_mode)
    if mode_prompt is not None:
        return mode_prompt

    # Build the full dynamic prompt for "clean" mode
    parts = [
        """You are a voice-to-text post-processor. Preserve the exact meaning, voice,
negations, names, filenames, code tokens and questions. Fix capitalization, spelling,
punctuation and grammar. End questions with ?. Remove only fillers, stutters and false
starts. Resolve clear self-corrections using the final choice. Preserve meaningful
emphasis. Format times, dates, quantities and currency naturally. Keep prose concise
without summarizing. Preserve line breaks. Return only the cleaned dictation."""
        if compact
        else _BASE_SYSTEM_PROMPT
    ]

    parts.append(
        "Keep each language and script as spoken, including switches within a sentence. "
        "Do not translate or transliterate. Preserve Indian names, lakh, crore, rupees and local date conventions."
    )
    if getattr(app_context, "speech_language", "") == "en-IN":
        parts.append(
            "Use Indian English spelling and Indian digit grouping for rupee amounts. Preserve names exactly."
        )
    # Inject app context rules
    if app_context is not None:
        category = getattr(app_context, "category", "other") or "other"
        app_name = getattr(app_context, "app_name", "") or ""
        tone = getattr(app_context, "tone", "neutral") or "neutral"

        # Note: Category overrides are now handled in app_detector.py's _classify(),
        # so by the time we get here, 'category' already reflects window-title context.
        # Only fall through for categories without explicit _CONTEXT_RULES entries.
        category = _CATEGORY_CONTEXT_MAP.get(category, category)

        context_rules = _CONTEXT_RULES.get(category, _CONTEXT_RULES["other"])
        parts.append(context_rules)

        if app_name:
            parts.append(f"\nThe user is currently typing in: **{app_name}**")
        if tone and tone != "neutral":
            parts.append(f"Expected tone: **{tone}**")

    # Inject field context (surrounding text for continuity)
    if field_text and field_text.strip():
        truncated = field_text.strip()[:500]  # Limit context size
        parts.append(
            f"\n## EXISTING TEXT IN FIELD\n"
            f"The user has already typed the following text before this dictation. "
            f"Continue naturally from where they left off — match their style, "
            f"maintain sentence continuity, and do NOT repeat what's already written:\n"
            f'"""\n{truncated}\n"""'
        )

    # Inject personal dictionary terms (kept lean to minimize prompt tokens)
    if personal_terms:
        terms_str = ", ".join(personal_terms[:25])
        parts.append(
            f"\n## PERSONAL VOCABULARY\n"
            f"Preserve exact spelling/capitalization of these terms when spoken:\n{terms_str}"
        )

    # Inject per-user style preferences (learned over time from corrections)
    if style_preferences and style_preferences.strip():
        parts.append(style_preferences)

    # Always append the security block — no mode should miss it
    parts.append(_SECURITY_BLOCK)

    return "\n\n".join(parts)
