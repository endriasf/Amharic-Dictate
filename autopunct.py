"""
Full stops and question marks nobody said. The speech model can't write punctuation (its symbols
have none), so the app adds it: a mark goes after a word that usually ends a sentence, when the
speaker pauses there. Amharic sentences end with their verb, which makes this possible.
Ported from the Amharic Notes iPhone app (AutoPunctuation.swift, December 2026), where it marked
87% of the sentence ends in FLEURS recordings and put a mark after about 1% of the words inside
sentences. Commas are left to the speaker.
"""
import os

from textproc import fold, split_word

PAUSE_S = 0.23            # a pause this long counts, from the last letter to the next word
QUESTION_REACH = 3        # how far before the end a question word may be, in words

_ENDINGS = None


def _endings():
    global _ENDINGS
    if _ENDINGS is None:
        sets, current = {"closing": set(), "open": set()}, None
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sentence_endings.txt")
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if line.startswith("[") and line.endswith("]"):
                        current = line[1:-1]
                        continue
                    if current in sets:
                        sets[current].update(line.split())
        except OSError:
            pass
        _ENDINGS = sets
    return _ENDINGS


def closes(word: str) -> bool:
    """Whether a sentence can end with this word. The longest ending that fits decides."""
    letters = "^" + fold(word)
    if len(letters) <= 2 or not all(0x1200 <= ord(c) <= 0x135A for c in letters[1:]):
        return False
    e = _endings()
    for start in [0] + list(range(max(1, len(letters) - 7), max(2, len(letters)))):
        ending = letters[start:]
        if ending in e["closing"]:
            return True
        if ending in e["open"]:
            return False
    return False


def _set(words: str):
    return {fold(w) for w in words.split()}


# "What is…": a question wherever they stand
_CLEAR = _set("ምንድን ለምንድን ምንድነው ምንድንነው ለምንድነው ምንድናቸው ምንድናት ማነው ማነህ ማነሽ ማናቸው ልትነግረኝ ልትነግሪኝ "
              "ልትነግሩኝ ልትሰጠኝ ልትረዱኝ ልትረዳኝ")
# question words that count near the end of the sentence
_ASKING = _set("እንዴት ማን ማንን የማን ለማን ከማን የት ወዴት ከየት የየት መቼ መች ከመቼ እስከመቼ ስንት በስንት ከስንት ምን ለምን በምን "
               "ከምን የምን ስለምን የትኛው የትኛዋ የትኛውን የትኞቹ በየትኛው ከየትኛው የቱ")
_LAST_WORDS = _set("ወይ እንዴ ይሆን አይደል አይደለምን ነውን ነህን ነበርን ይቻላልን")
# "ምን እንደሆነ አላውቅም": the question word belongs to a clause inside the sentence
_INSIDE_STARTS = [fold(w) for w in ("እንደ", "እንዲ", "ቢ", "ብ", "የሚ", "ሳ", "ም")]


def is_question(sentence) -> bool:
    words = [fold(w) for w in sentence]
    if not words:
        return False
    last = words[-1]
    if last in _LAST_WORDS or last in _ASKING or last in _CLEAR:
        return True
    for i, word in enumerate(words):
        after = words[i + 1:]
        if word in _CLEAR and not any(w.startswith(fold("እንደ")) or w.startswith(fold("ስለ")) for w in after):
            return True
        if word in _ASKING and len(after) <= QUESTION_REACH and not any(
                any(w.startswith(s) for s in _INSIDE_STARTS) or w.endswith("ም") for w in after):
            return True
    return False


def _is_asking_end(word: str) -> bool:
    f = fold(word)
    return f in _LAST_WORDS or f in _ASKING or f in _CLEAR


def _ends_sentence(text: str) -> bool:
    return "\n" in text or any(m in split_word(text)[2] for m in ("።", "?", "!"))


def _words(phrase: str):
    from extras import phrase_words
    return phrase_words(phrase)


def mark_phrase(committed, index: int, pauses, only_last: bool, at_pause: bool) -> bool:
    """Add marks to committed[index]. `pauses[i]`: the speaker paused after word i (inside the
    phrase); `at_pause`: after its last word. Returns whether its last word got one."""
    from extras import phrase_text
    sentence = []                                   # the sentence so far, from earlier phrases
    for phrase in reversed(committed[:index]):
        done = False
        for word in reversed(_words(phrase)):
            if _ends_sentence(word) or len(sentence) >= 40:
                done = True
                break
            sentence.insert(0, split_word(word)[1])
        if done:
            break
    words = _words(committed[index])
    marked = False
    for i, word in enumerate(words):
        is_last = i == len(words) - 1
        marked = False
        if _ends_sentence(word):
            sentence = []
            continue
        pre, core, after = split_word(word)
        sentence.append(core)
        paused = at_pause if is_last else (i < len(pauses) and pauses[i])
        if not paused or (only_last and not is_last) or after or len(sentence) <= 1:
            continue
        question = is_question(sentence)
        fits = (closes(core) or _is_asking_end(core)) if question else closes(core)
        if not fits:
            continue
        words[i] = word + ("?" if question else "።")
        sentence = []
        marked = is_last
    committed[index] = phrase_text(words)
    return marked


def apply(committed, pauses, at_pause: bool, gap_before_s=None, previous_was_cut: bool = False) -> bool:
    """Add marks to the newest phrase. `at_pause`: the speaker stopped after it (it wasn't cut
    because it got long). `gap_before_s`: the silence before it; when the phrase before was cut,
    only now is it clear whether there was a pause there. Returns whether its last word got one."""
    if not committed or not committed[-1].strip():
        return False
    if len(committed) > 1 and previous_was_cut and gap_before_s is not None and gap_before_s >= PAUSE_S:
        mark_phrase(committed, len(committed) - 2, [], only_last=True, at_pause=True)
    return mark_phrase(committed, len(committed) - 1, pauses, only_last=False, at_pause=at_pause)
