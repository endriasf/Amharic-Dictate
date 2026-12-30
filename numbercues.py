"""
Numbers, read from more than the model's first choice. Ported from the Amharic Notes iPhone app
(NumberCues.swift, December 2026).

The model was trained on digits, not number words, so "አራት መቶ ዘጠና ሺ ስምንት መቶ አስራ አራት"
comes out as "4 900 814", often with zeros missing. But it still half-hears the words: where መቶ
is said, the letter ቶ gets a small probability, and where ሺ is said, ሺ does. Checked on 71 FLEURS
recordings with numbers and Endrias's own test dictations (24 Dec 2026).

Only numbers with a cue are touched, and only when everything heard fits one number. What the
model wrote stays as an alternative.
"""
import numpy as np

from textproc import NUMBER_WORDS, fold, formatted

CUE_LEVEL = 0.004
TENS_LEVEL = 0.02          # "0" at this level right after a digit, before the word ends: ዘጠና (90), not ዘጠኝ (9)
LAST_TENS_LEVEL = 0.1      # the same after መቶ, where nothing else marks it: "1 4" for መቶ አርባ (140)


def _is_special(tok: str) -> bool:
    return len(tok) > 1 and ((tok.startswith("[") and tok.endswith("]")) or (tok.startswith("<") and tok.endswith(">")))


def greedy_words(ids, id2tok, blank, delim):
    """Words from greedy CTC ids: [{"text", "start", "end" (frames), "letters": [(frame, letter)]}]."""
    words, cur, previous = [], None, -1
    for t, i in enumerate(ids):
        i = int(i)
        if i == previous:
            if cur and i != blank and i != delim:
                cur["end"] = t                     # a held letter stretches the word
            continue
        previous = i
        if i == blank:
            continue
        tok = id2tok.get(i, "")
        if i == delim or not tok or _is_special(tok):
            if cur:
                words.append(cur)
            cur = None
            continue
        if cur is None:
            cur = {"text": "", "start": t, "end": t, "letters": []}
        cur["text"] += tok
        cur["end"] = t
        cur["letters"].append((t, tok))
    if cur:
        words.append(cur)
    return words


def _is_digit(s: str) -> bool:
    return len(s) == 1 and "0" <= s <= "9"


def mend_numbers(words, probs, frame_s, id2tok):
    """`words` as from greedy_words; returns [(text, alternatives or None)] with numbers mended."""
    tok2id = {t: i for i, t in id2tok.items()}
    frames = probs.shape[0]
    zero, to = tok2id.get("0"), tok2id.get("ቶ")
    shi = [tok2id[t] for t in ("ሺ", "ሽ") if t in tok2id]
    bar = tok2id.get("|")
    plain = [(w["text"], None) for w in words]
    if frames == 0 or zero is None or to is None or not shi:
        return plain
    rows = probs / np.maximum(probs.sum(axis=1, keepdims=True), 1e-30)

    def probability(frame, wanted):
        return float(rows[frame, wanted].sum())

    out, i = [], 0
    while i < len(words):
        first = words[i]["letters"]
        start = next((k for k, (_, t) in enumerate(first) if _is_digit(t)), None)
        if start is None:
            out.append(plain[i])
            i += 1
            continue
        number = list(first[start:])
        st = {"suffix": "", "suffix_frame": None}
        j = i

        def cut_suffix():
            end = max((k for k, (_, t) in enumerate(number) if _is_digit(t)), default=None)
            if end is None:
                return
            st["suffix"] = "".join(t for _, t in number[end + 1:])
            st["suffix_frame"] = number[end + 1][0] if st["suffix"] else None
            if number[end][1] == "6" and st["suffix"] in ("ስ", "ስት", "ት"):      # "26ስ": the end of ስድስት
                st["suffix"] = ""
            del number[end + 1:]

        cut_suffix()
        gaps = []
        while (not st["suffix"] and j + 1 < len(words) and _is_digit(words[j + 1]["letters"][0][1])
               and (words[j + 1]["letters"][0][0] - number[-1][0]) * frame_s <= 1.2):
            j += 1
            gaps.append(words[j]["letters"][0][0])
            number += words[j]["letters"]
            cut_suffix()
        # "40ሺ0": the letters are a cue like any other; other letters inside aren't a number
        if not all(_is_digit(t) or t in "ሺሽህ" for _, t in number):
            out += plain[i:j + 1]
            i = j + 1
            continue
        number = [(f, t) for f, t in number if _is_digit(t)]
        next_word = words[j + 1]["text"] if j + 1 < len(words) else ""
        last = number[-1][0]
        limit = min(frames - 1, last + int(0.5 / frame_s))
        if st["suffix_frame"] is not None:
            limit = min(limit, st["suffix_frame"] - 1)
        if j + 1 < len(words):
            limit = min(limit, words[j + 1]["letters"][0][0] - 1)

        def cues(wanted):
            found, f = [], number[0][0] + 1
            while f <= limit:
                if probability(f, wanted) < CUE_LEVEL:
                    f += 1
                    continue
                best, best_p = f, 0.0
                while f <= limit and probability(f, wanted) >= CUE_LEVEL / 2:
                    p = probability(f, wanted)
                    if p > best_p:
                        best, best_p = f, p
                    f += 1
                found.append(best)
            return found

        hundreds, thousands = cues([to]), cues(shi)
        # the word itself was written: the text rules take care of it
        if next_word.startswith("መቶ"):
            hundreds = [h for h in hundreds if h <= last]
        if next_word.startswith("ሺ") or next_word.startswith("ሽ"):
            thousands = [t for t in thousands if t <= last]

        written = "".join(t for _, t in number)
        value = other = None
        if hundreds or thousands:
            def is_last_tens(digit):
                if limit <= digit:
                    return False
                return any(probability(f, [zero]) >= LAST_TENS_LEVEL
                           for f in range(digit + 1, min(limit, digit + int(0.3 / frame_s)) + 1))

            def is_tens(digit, end):
                # up to the clearest word end between the digit and ሺ
                if end <= digit + 1 or bar is None:
                    return False
                span = list(range(digit + 1, end))
                ends = [probability(f, [bar]) for f in span]
                m = max(ends)
                stop = span[ends.index(m)] if m >= 0.02 else end - 1
                return any(f < stop and probability(f, [zero]) >= TENS_LEVEL for f in span)

            value, other = _read_number(number, gaps, hundreds, thousands, is_last_tens, is_tens)
        # "2005": already right by one reading, and no zeros at the end to have lost count of
        if other is not None and str(other) == written and not written.endswith("000"):
            value = None
        if value is not None and (str(value) != written or j > i):
            prefix = "".join(t for _, t in first[:start])
            apart = " ".join(w["text"] for w in words[i:j + 1])
            leading = NUMBER_WORDS.get(int(number[0][1]), "") if number else ""
            kept = "" if prefix and fold(leading).startswith(fold(prefix)) else prefix      # "ስ826"
            suffix = st["suffix"]
            is_money = suffix in ("ብር", "ብ")                                             # "940ብ"
            if is_money:
                suffix = ""
            alts = [apart] + [a for a in ([kept + formatted(other) + suffix] if other is not None else []) if a != apart]
            out.append((kept + formatted(value) + suffix, alts))
            if is_money:
                out.append(("ብር", None))
        else:
            out += plain[i:j + 1]
        i = j + 1
    return out


def _read_number(letters, gaps, hundreds, thousands, is_last_tens, is_tens):
    """The number these digits and cues spell, and the other reading of its thousands."""
    def marks(after, before):
        allm = [(f, 1, ("digit", int(t), f)) for f, t in letters]
        allm += [(g, 0, ("gap",)) for g in gaps]
        allm += [(h, 2, ("hundred",)) for h in hundreds]
        return [m for f, o, m in sorted((x for x in allm if after < x[0] < before), key=lambda x: (x[0], x[1]))]

    def part(ms, tens):
        hundred, digits, gap_inside, seen_hundred, last_frame = 0, [], False, False, 0
        for m in ms:
            if m[0] == "digit":
                d, frame = m[1], m[2]
                last_frame = frame
                h = next((x for x in digits if x != 0), None)
                if gap_inside and d != 0 and h is not None:
                    # "30 90" and "8 94": there's no such number, so መቶ was said between
                    if seen_hundred or digits[0] != h or any(x != 0 for x in digits[1:]):
                        return None
                    hundred, digits, seen_hundred, gap_inside = h * 100, [], True, False
                digits.append(d)
            elif m[0] == "gap":
                gap_inside = any(x != 0 for x in digits)     # before the first digit it says nothing
            else:
                if seen_hundred or not digits or digits[0] == 0 or any(x != 0 for x in digits[1:]):
                    return None
                hundred, digits, seen_hundred, gap_inside = digits[0] * 100, [], True, False
        while digits and digits[0] == 0:
            digits.pop(0)
        if seen_hundred and len(digits) >= 3 and digits[1] == 0 and digits[2] != 0:    # "60 1" for ስልሳ አንድ
            del digits[1]
        most = 2 if seen_hundred else 3
        if tens is not None:
            while digits and digits[-1] == 0:
                digits.pop()
            if tens and digits and len(digits) < most:
                digits.append(0)
        else:
            while len(digits) > most and digits[-1] == 0:
                digits.pop()
            if seen_hundred and len(digits) == 1 and digits[0] > 1 and is_last_tens(last_frame):
                digits.append(0)
        if len(digits) > most:
            return None
        v = 0
        for d in digits:
            v = v * 10 + d
        return hundred + v

    big = 10 ** 9
    if not thousands:
        return part(marks(-1, big), None), None
    first_cue, last_cue = thousands[0], thousands[-1]
    # one ሺ, possibly in two pieces with nothing but zeros between
    if any(first_cue < f < last_cue and t != "0" for f, t in letters) or last_cue - first_cue > 12:
        return None, None
    digit = next((f for f, t in reversed(letters) if f < first_cue and t != "0"), None)
    if digit is None:
        return None, None
    tens = is_tens(digit, first_cue)
    before = marks(-1, first_cue)
    left = part(before, tens)
    right = part(marks(last_cue, big), None)
    if not left or right is None:
        return None, None
    o = part(before, not tens)
    other = o * 1_000 + right if o and o != left else None
    if left == 20 and 1 <= right <= 99 and other is not None:      # 2005 rather than 20,005
        return other, left * 1_000 + right
    return left * 1_000 + right, other


def mend_greedy(probs, id2tok, blank, delim, frame_s, mend=True):
    """Greedy words for these probabilities, numbers mended: (words, {new word: alternatives})."""
    ids = probs.argmax(axis=1)
    words = greedy_words(ids, id2tok, blank, delim)
    pairs = mend_numbers(words, probs, frame_s, id2tok) if mend else [(w["text"], None) for w in words]
    return [t for t, _ in pairs], {t: a for t, a in pairs if a}


def apply_to_text(final_text: str, greedy, mended) -> str:
    """Put mended numbers into the decoder's text: each changed run of greedy words is replaced
    where the same words appear in `final_text` (the dictionary decoder keeps digits as they are)."""
    import difflib
    if greedy == mended:
        return final_text
    out = final_text.split(" ")
    sm = difflib.SequenceMatcher(a=greedy, b=mended, autojunk=False)
    for tag, a0, a1, b0, b1 in sm.get_opcodes():
        if tag == "equal":
            continue
        old, new = greedy[a0:a1], mended[b0:b1]
        if not old:
            continue
        for k in range(len(out) - len(old) + 1):
            if out[k:k + len(old)] == old:
                out[k:k + len(old)] = new
                break
    return " ".join(out)
