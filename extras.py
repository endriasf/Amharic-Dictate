"""
Snippets, remembered corrections, filler removal and spoken lists, on top of textproc.
Ported from the Amharic Notes iPhone app (DictationExtras.swift, December 2026).

Words here are plain strings; marks (። ፣ ?) are tokens of their own while a phrase is being
processed (textproc.tokenize), and attached to their word in finished text.
"""
import re

from textproc import MARKS, _PUNCT, _close, _edit_distance, _skel, fold, split_word

# "cue + አስገባ" (insert) puts a snippet in the middle of a sentence
INSERT_WORDS = {fold(w) for w in ("አስገባ", "አስገቢ", "አስገባው", "አስገቢው", "አስገባልኝ", "አስገቢልኝ")}


# --------------------------------------------------------------------------
# Snippets: a short spoken cue that is replaced by a longer saved text
# --------------------------------------------------------------------------
def cue_words(cue: str):
    """The cue as the rules compare it: folded words without punctuation."""
    out = []
    for w in re.sub(r"[።፣፤፥፦፧?!,.]", " ", cue or "").split():
        core = fold(split_word(w)[1])
        if core:
            out.append(core)
    return out


def _cues(snippets):
    pairs = [(s, cue_words(s.get("cue", ""))) for s in snippets or []]
    pairs = [(s, c) for s, c in pairs if c and (s.get("text") or "").strip()]
    return sorted(pairs, key=lambda p: -len(p[1]))


def find_snippet(tokens, snippets):
    """(before, saved text, after) when the phrase holds a snippet, else None. A cue counts only
    when it's the whole phrase (a pause before and after it) or is followed by "አስገባ", so the
    same words inside an ordinary sentence are left alone."""
    if not snippets:
        return None
    spoken = [i for i, t in enumerate(tokens) if t not in _PUNCT]
    folded = [fold(tokens[i]) for i in spoken]
    if not folded:
        return None
    cues = _cues(snippets)
    for snippet, cue in cues:
        if folded == cue:
            return [], snippet["text"].strip(), []
    for insert in range(1, len(folded)):
        if folded[insert] not in INSERT_WORDS:
            continue
        for exact in (True, False):                    # one letter off is fine: "insert" was said
            for snippet, cue in cues:
                if insert < len(cue):
                    continue
                heard = folded[insert - len(cue):insert]
                if all((h == c) if exact else _close(h, c) for h, c in zip(heard, cue)):
                    first, last = spoken[insert - len(cue)], spoken[insert]
                    return list(tokens[:first]), snippet["text"].strip(), list(tokens[last + 1:])
    return None


def late_insert(text: str, committed, last_was_snippet: bool, snippets):
    """"አስገባ" said after a pause, so it begins the next phrase. After a snippet that already went
    in, the word is only dropped; after a cue that ended a sentence ("ወደ አድራሻዬ … አስገባ"), the
    cue is replaced now. Returns the new phrase's text (maybe ""); may change committed[-1]."""
    if not snippets or not text:
        return text
    words = text.split(" ")
    if fold(split_word(words[0])[1]) not in INSERT_WORDS:
        return text
    rest = " ".join(words[1:]).lstrip(MARKS + " ")
    if last_was_snippet:
        return rest
    if not committed:
        return text
    heard_words = committed[-1].rstrip(" ").split(" ")
    heard = [fold(split_word(w)[1]) for w in heard_words]
    for snippet, cue in _cues(snippets):
        if heard[-len(cue):] == cue:
            kept = heard_words[:-len(cue)]
            committed[-1] = " ".join(kept + [snippet["text"].strip()]).strip(" ")
            return rest
    return text


# --------------------------------------------------------------------------
# Fillers
# --------------------------------------------------------------------------
_FILLER_RE = re.compile(r"^(?:[እኧ]*ኧ[እኧ]*|እ+|[እኧህ]ም+|[እኧ]ህ+ም*)$")
# Words that are only ever doubled by a stumble. Amharic doubles many others on purpose
# (ቀስ ቀስ, ቶሎ ቶሎ, ሁለት ሁለት), so nothing else is touched.
NEVER_DOUBLED = {fold(w) for w in (
    "እኔ", "አንተ", "አንቺ", "እሱ", "እሷ", "እኛ", "እናንተ", "እነሱ", "እርስዎ", "ይህ", "ይሄ", "ይህን", "ይህንን", "ያንን",
    "ግን", "እና", "ወይም", "ስለዚህ", "ምክንያቱም", "ነገር", "ወደ", "ስለ", "እንደ", "ከዚያ", "ከዛ", "ከዚህ", "እዚህ", "እዚያ",
    "ነው", "ነበር", "የእኔ", "የእሱ", "የእሷ", "የእኛ", "እንዲሁም", "ከእኔ", "ለእኔ")}


def is_filler(word: str) -> bool:
    return bool(_FILLER_RE.match(fold(word)))


def remove_fillers(tokens):
    """Drops እ, እእ, ኧ, እምም… and small words said twice by a stumble (እኔ እኔ)."""
    soft = {"፣", "፥"}
    out, after_filler = [], False
    for token in tokens:
        if is_filler(token):
            after_filler = True
            continue
        if after_filler and token in soft:              # the comma after "እ…" goes with it
            continue
        after_filler = False
        if token in _PUNCT:
            out.append(token)
            continue
        word = fold(token)
        if word in NEVER_DOUBLED:
            previous = len(out) - 1
            if previous > 0 and out[previous] in soft:   # "እኔ፣ እኔ"
                previous -= 1
            if previous >= 0 and fold(out[previous]) == word:
                del out[previous:]
        out.append(token)
    return out


# --------------------------------------------------------------------------
# Remembered corrections
# --------------------------------------------------------------------------
def _is_amharic_word(w: str) -> bool:
    return len(w) >= 2 and all(0x1200 <= ord(c) <= 0x135A for c in w)


def can_remember(heard: str, wanted: str) -> bool:
    """Whether to offer to always change `heard` to `wanted`: two single Amharic words that look
    alike, where `heard` isn't an ordinary word (changing ነው every time would damage other text)."""
    from textproc import is_user_word, lexicon
    if heard == wanted or not _is_amharic_word(heard) or not _is_amharic_word(wanted):
        return False
    if is_user_word(heard) or lexicon().get(heard, 0) >= 5:
        return False
    a, b = _skel(fold(heard)), _skel(fold(wanted))
    return _edit_distance(a, b) <= max(1, max(len(a), len(b)) // 2)


def apply_corrections(text: str, corrections, alternatives=None) -> str:
    """Words the user asked to always change (heard -> wanted), whole words only. What was heard
    becomes the first alternative, so it can be put back."""
    if not corrections or not text:
        return text
    out = []
    for w in text.split(" "):
        pre, core, suf = split_word(w)
        wanted = corrections.get(core)
        if wanted and wanted != core:
            if alternatives is not None:
                old = alternatives.get(core, [])
                alternatives[wanted] = [core] + [a for a in old if a not in (wanted, core)]
            w = pre + wanted + suf
        out.append(w)
    return " ".join(out)


# --------------------------------------------------------------------------
# Spoken lists: "አንደኛ … ሁለተኛ …" becomes a numbered list, one item to a line
# --------------------------------------------------------------------------
_ORDINALS = {fold(k): v for k, v in (("አንደኛ", 1), ("ሁለተኛ", 2), ("ሶስተኛ", 3), ("አራተኛ", 4), ("አምስተኛ", 5),
                                      ("ስድስተኛ", 6), ("ሰባተኛ", 7), ("ስምንተኛ", 8), ("ዘጠነኛ", 9), ("አስረኛ", 10),
                                      ("አደኛ", 1))}                       # as the model has written አንደኛ
# words after an ordinal that make it part of an ordinary expression: these exactly…
_ORDINARY = {fold(w) for w in ("ዙር", "ቀን", "ልጅ", "ልጄ", "ልጁ", "ፎቅ", "ጊዜ", "ወጣ", "ሆነ", "ሆኖ", "ነው", "ነኝ", "ናት",
                                "ነች", "ናቸው", "ነበር", "ወር", "ሰው", "ባሌ", "እና")}
# …and anything that begins with these
_ORDINARY_STARTS = [fold(w) for w in ("ደረጃ", "ክፍል", "አመት", "መንገድ", "አለም", "ምእራፍ", "ወጥቷ", "ወጥታ", "ወጥቶ",
                                       "ወጣሁ", "የወጣ", "የሆነ", "ዲግሪ", "ሳምንት", "ወንድም", "እህት", "ሚስት", "ተማሪ")]
LONGEST_ITEM = 80          # in words: past this, "second" probably belongs to something else


def ordinal_value(word: str):
    core = split_word(word)[1]
    if not core.endswith("ኛ"):
        return None
    v = _ORDINALS.get(fold(core))
    if v:
        return v
    stem = core[:-1]
    if stem and all("0" <= c <= "9" for c in stem):              # 11ኛ
        return int(stem)
    return None


def resembles(word: str, n: int) -> bool:
    """`word` said as the item the list is waiting for, with one letter missing or wrong ("ስድስኛ"
    for ስድስተኛ). An extra letter is a prefix ("የአምስተኛ"), so it doesn't count."""
    heard = fold(split_word(word)[1])
    if 11 <= n <= 19:                          # አስራ ሁለተኛ, the twelfth, heard as "2ኛ" or ሁለተኛ
        return ordinal_value(word) == n - 10
    if n == 10 and heard in ("አ0ኛ", "አ0ረኛ", "1ስኛ", "1ረኛ", "1ስረኛ", "አስ0ኛ"):
        return True
    target = next((k for k, v in _ORDINALS.items() if v == n and n > 1), None)
    if n <= 1 or len(heard) < 3 or not heard.endswith("ኛ") or not target:
        return False
    return heard[0] == target[0] and len(heard) <= len(target) and _edit_distance(heard, target) == 1


def phrase_words(phrase: str):
    """A committed phrase as words; a line break stays at the end of its word."""
    return [w for w in re.split(r"(?<=\n)| ", phrase) if w != ""]


def phrase_text(words) -> str:
    s = ""
    for w in words:
        if s and not s.endswith("\n"):
            s += " "
        s += w
    return s


def apply_spoken_lists(committed, alternatives) -> bool:
    """Turn "አንደኛ … ሁለተኛ …" in the committed phrases into "1. … 2. …", each item on its own line.
    Only when "second" follows "first", each at the start of a phrase or sentence with words
    between them, and neither goes with a word like ደረጃ or ክፍል. So nothing changes until the
    second item is said, and an ordinary "አንደኛ ደረጃ" stays as it is. Returns whether it changed."""
    phrases = [phrase_words(p) for p in committed]
    last = None                     # (phrase, word, flat) of the item before
    last_converted = False
    nxt, flat, previous_text = 1, 0, None
    changes = []
    for p, words in enumerate(phrases):
        for w, word in enumerate(words):
            here = (p, w, flat)
            try:
                core = split_word(word)[1]
                # an item made earlier: "2." that was "ሁለተኛ"
                if core.endswith(".") and core[:-1].isdigit():
                    n = int(core[:-1])
                    was = (alternatives.get(core) or [None])[0]
                    if was and (ordinal_value(was) == n or resembles(was, n)):
                        last, last_converted, nxt = here, True, n + 1
                        continue
                n = nxt if resembles(word, nxt) else ordinal_value(word)
                if n is None or not (n == 1 or n == nxt):
                    continue
                starts_here = w == 0 or previous_text is None or any(
                    previous_text.endswith(m) for m in ("\n", "።", "?", "!", "፣", "፤", "፦"))
                following = words[w + 1] if w + 1 < len(words) else (
                    phrases[p + 1][0] if p + 1 < len(phrases) and phrases[p + 1] else None)
                is_ordinary = False
                if following is not None:
                    f = fold(split_word(following)[1])
                    is_ordinary = f in _ORDINARY or any(f.startswith(s) for s in _ORDINARY_STARTS)
                # items are often said in one breath: without a pause, the number must be the one the
                # list is waiting for, and more words must follow it
                continues = n > 1 and following is not None and (last_converted or (last and last[0] == p))
                if not (starts_here or continues) or is_ordinary:
                    continue
                if n == 1:
                    last, last_converted, nxt = here, False, 2
                elif last and 1 < flat - last[2] <= LONGEST_ITEM:
                    if not last_converted:
                        changes.append((last, n - 1))
                    changes.append((here, n))
                    last, last_converted, nxt = here, True, n + 1
            finally:
                flat += 1
                previous_text = word
    if not changes:
        return False
    for (p, w, _), n in changes:
        old = phrases[p][w]
        pre, core, suf = split_word(old)
        marker = f"{n}."
        alternatives[marker] = [core]
        phrases[p][w] = pre + marker
        # the item starts a new line
        pp, ww = p, w - 1
        while ww < 0 and pp > 0:
            pp -= 1
            ww = len(phrases[pp]) - 1
        if ww < 0 or phrases[pp][ww].endswith("\n"):
            continue
        text = phrases[pp][ww]
        while len(text) > 1 and text[-1] in "፣፥":
            text = text[:-1]
        phrases[pp][ww] = text + "\n"
    for i, words in enumerate(phrases):
        committed[i] = phrase_text(words)
    return True


# --------------------------------------------------------------------------
# Committing a finished phrase (used by the dictation engine and the tests)
# --------------------------------------------------------------------------
_LEADING_MARKS_RE = re.compile(r"^([።፣፤፥፦፧?!)»]+)\s*")


def commit_phrase(committed, text: str, alternatives, cfg, state, gap_s: float = 9.9,
                  pauses=(), at_pause: bool = True, snippet_at_end: bool = False):
    """Add one finished phrase to `committed` (a list of phrase texts) and apply the rules that
    look across phrases: a late "አስገባ", marks said at the start of a phrase, amounts split by
    a breath, spoken lists and automatic punctuation. `state` (a dict) carries what the next
    phrase needs to know. Returns the text that was added as a new phrase ("" if none)."""
    from textproc import join_numbers, with_mark
    import autopunct
    text = late_insert(text, committed, state.get("last_was_snippet", False), cfg.get("snippets"))
    state["last_was_snippet"] = bool(snippet_at_end) and bool(text)
    added = ""
    m = _LEADING_MARKS_RE.match(text)
    if m and committed:                                   # a mark said after a pause: it goes on the word before
        for ch in m.group(1):
            last = committed[-1].rstrip(" ")
            committed[-1] = last + ch if ch in ")»" else with_mark(last, ch)    # one mark: the last one said
        text = text[m.end():]
        state["last_was_marked"] = False
    if text:
        committed.append(text)
        added = text
        pauses = list(pauses)
        if cfg.get("numbers_to_digits", True) and join_numbers(committed, gap_s, alternatives):
            pauses = pauses[1:]                           # its first word went to the phrase before
        if cfg.get("spoken_lists", True):
            apply_spoken_lists(committed, alternatives)
        marked = False
        if cfg.get("auto_punctuation", True) and not state.get("last_was_snippet"):
            marked = autopunct.apply(committed, pauses, at_pause, gap_s, state.get("previous_was_cut", False))
        state["last_was_marked"] = marked
    state["previous_was_cut"] = not at_pause
    return added
