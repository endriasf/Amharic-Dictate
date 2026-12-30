"""
Tests for the dictation text rules: numbers, snippets, fillers, spoken lists, corrections and
automatic punctuation. The cases come from the Amharic Notes iPhone app's tests (December 2026),
including the recordings Endrias tested with. Run: python -m unittest discover tests
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import autopunct  # noqa: E402
import extras  # noqa: E402
from textproc import finish_phrase, join_phrases, numbers_to_digits, with_mark  # noqa: E402

BASE = {"model_punctuation": True, "remove_fillers": False, "spoken_lists": False, "auto_punctuation": False,
        "snippets": [], "corrections": {}}


def options(**change):
    return {**BASE, **change}


def dictate(phrases, cfg, alternatives=None, pause_after_first=None):
    """Phrases as the dictation engine would commit them, one per string, each after a pause."""
    committed, state = [], {}
    alternatives = {} if alternatives is None else alternatives
    for phrase in phrases:
        info = {}
        text = finish_phrase(phrase, cfg, info)
        alternatives.update(info.get("alternatives", {}))
        text = extras.apply_corrections(text, cfg.get("corrections"), alternatives)
        extras.commit_phrase(committed, text, alternatives, cfg, state, gap_s=1.0, pauses=[], at_pause=True,
                             snippet_at_end=info.get("snippet_at_end", False))
    return committed


def text(phrases, cfg, alternatives=None):
    return join_phrases(dictate(phrases, cfg, alternatives)).strip(" ")


def process(heard):
    return finish_phrase(heard, {})


SNIPPETS = options(snippets=[
    {"cue": "አድራሻዬ", "text": "ቦሌ ክፍለ ከተማ፣ ቤት ቁጥር ሃያ\nአዲስ አበባ"},
    {"cue": "የሥራ አድራሻዬ", "text": "ካዛንቺስ"},
    {"cue": "ሰላምታ!", "text": "Dear Sir?"},
])
LISTS = options(spoken_lists=True)


class Snippets(unittest.TestCase):
    def test_said_on_its_own(self):
        self.assertEqual(text(["ነገ ና", "አድራሻዬ"], SNIPPETS), "ነገ ና ቦሌ ክፍለ ከተማ፣ ቤት ቁጥር ሃያ\nአዲስ አበባ")
        self.assertEqual(text(["አድራሻዬ።"], SNIPPETS), "ቦሌ ክፍለ ከተማ፣ ቤት ቁጥር ሃያ\nአዲስ አበባ")
        self.assertEqual(text(["የስራ አድራሻዬ"], SNIPPETS), "ካዛንቺስ")
        self.assertEqual(text(["ሰላምታ"], SNIPPETS), "Dear Sir?")

    def test_cue_inside_a_sentence_is_left_alone(self):
        self.assertEqual(text(["አድራሻዬ ተቀይሯል"], SNIPPETS), "አድራሻዬ ተቀይሯል")
        self.assertEqual(text(["አድራሻዋ"], SNIPPETS), "አድራሻዋ")

    def test_inserted_in_a_sentence(self):
        self.assertEqual(text(["ወደ የሥራ አድራሻዬ አስገባ ላክልኝ።"], SNIPPETS), "ወደ ካዛንቺስ ላክልኝ።")
        self.assertEqual(text(["ሃያ አምስት ሰው አድራሻዬን አስገባ"], SNIPPETS), "25 ሰው ቦሌ ክፍለ ከተማ፣ ቤት ቁጥር ሃያ\nአዲስ አበባ")
        self.assertEqual(text(["ገንዘቡን አስገባ"], SNIPPETS), "ገንዘቡን አስገባ")

    def test_insert_said_after_a_pause(self):
        self.assertEqual(text(["የሥራ አድራሻዬ", "አስገባ"], SNIPPETS), "ካዛንቺስ")
        self.assertEqual(text(["የሥራ አድራሻዬ", "አስገባው። ነገ ና"], SNIPPETS), "ካዛንቺስ ነገ ና")
        self.assertEqual(text(["ወደ የሥራ አድራሻዬ።", "አስገባ"], SNIPPETS), "ወደ ካዛንቺስ")
        self.assertEqual(text(["ገንዘቡን", "አስገባ"], SNIPPETS), "ገንዘቡን አስገባ")
        self.assertEqual(text(["የሥራ አድራሻዬ", "ነገ ና", "አስገባ"], SNIPPETS), "ካዛንቺስ ነገ ና አስገባ")


class Fillers(unittest.TestCase):
    def test_fillers(self):
        on = options(remove_fillers=True)
        self.assertEqual(text(["እ እኔ ኧኧ ነገ እምም እመጣለሁ"], on), "እኔ ነገ እመጣለሁ")
        self.assertEqual(text(["እ፣ ነገ እመጣለሁ።"], on), "ነገ እመጣለሁ።")
        self.assertEqual(text(["እኔ እኔ ነገ እመጣለሁ"], on), "እኔ ነገ እመጣለሁ")
        self.assertEqual(text(["እኔ፣ እ፣ እኔ ነኝ"], on), "እኔ ነኝ")
        self.assertEqual(text(["እእ"], on), "")
        self.assertEqual(text(["እ እኔ እኔ"], options()), "እ እኔ እኔ")

    def test_meaningful_doubles_and_real_words_stay(self):
        on = options(remove_fillers=True)
        for s in ["ቀስ ቀስ ብለህ ና", "ቶሎ ቶሎ በል", "ሁለት ሁለት ብር", "ትልቅ ትልቅ ቤት", "በጣም በጣም ጥሩ", "ኧረ ና", "እህል ገዛሁ",
                  "እሺ እሺ", "ማለት ነው", "እማ መጣች", "ነው።"]:
            self.assertEqual(text([s], on), s)


class Corrections(unittest.TestCase):
    def test_corrections(self):
        on = options(corrections={"ገርማ": "ግርማ"})
        alts = {}
        self.assertEqual(text(["ገርማ መጣ።"], on, alts), "ግርማ መጣ።")
        self.assertEqual(alts["ግርማ"], ["ገርማ"])
        self.assertEqual(text(["ከገርማ ጋር"], on), "ከገርማ ጋር")              # whole words only

    def test_which_fixes_are_worth_remembering(self):
        import textproc
        saved = textproc._LEX
        textproc._LEX = {"ነው": 90_000, "ነበር": 50_000, "ሰላም": 900}
        textproc.set_user_words(["አልማዝ"])
        try:
            can = extras.can_remember
            self.assertTrue(can("ገርማ", "ግርማ"))
            self.assertTrue(can("ብሩክታይት", "ብሩክታዊት"))
            self.assertFalse(can("ነው", "ነበር"))
            self.assertFalse(can("አልማዝ", "አልማዛ"))
            self.assertFalse(can("ገርማ", "ግርማ መጣ"))
            self.assertFalse(can("ገርማ", "Girma"))
            self.assertFalse(can("ጠረጰዛዎችን", "ቤት"))
            self.assertFalse(can("25", "26"))
        finally:
            textproc.set_user_words([])
            textproc._LEX = saved


class Lists(unittest.TestCase):
    def test_spoken_list(self):
        self.assertEqual(text(["የምንገዛው", "አንደኛ ወተት", "ሁለተኛ፣ ዳቦ እና ቅቤ", "ሦስተኛ ስኳር።"], LISTS),
                         "የምንገዛው\n1. ወተት\n2. ዳቦ እና ቅቤ\n3. ስኳር።")
        self.assertEqual(text(["አንደኛ ወተት፣ ሁለተኛ ዳቦ፣ ሶስተኛ ስኳር"], LISTS), "1. ወተት\n2. ዳቦ\n3. ስኳር")
        self.assertEqual(text(["አንደኛ", "ወተት", "ሁለተኛ", "ዳቦ"], LISTS), "1. ወተት\n2. ዳቦ")

    def test_list_said_without_pauses(self):
        self.assertEqual(text(["የእቃ ዝርዝር", "አንደኛ ዳቦ", "ሁለተኛ እንጀራ", "ሶስተኛ ቀይ ወጥ",
                               "አራተኛ ምስር አምስተኛ ድንች ስድስተኛ ምስር ሰ7ኛ አልጫ"], LISTS),
                         "የእቃ ዝርዝር\n1. ዳቦ\n2. እንጀራ\n3. ቀይ ወጥ\n4. ምስር\n5. ድንች\n6. ምስር\n7. አልጫ")
        self.assertEqual(text(["አንደኛ ወተት ሁለተኛ ዳቦ ሶስተኛ ስኳር"], LISTS), "1. ወተት\n2. ዳቦ\n3. ስኳር")
        self.assertEqual(text(["አንደኛ ወተት", "ሁለተኛ ዳቦ ሶስተኛ", "ስኳር"], LISTS), "1. ወተት\n2. ዳቦ\n3. ስኳር")

    def test_ordinals_inside_items_stay(self):
        self.assertEqual(text(["አንደኛ ወተት", "ሁለተኛ ለልጄ ሶስተኛ ክፍል መጽሐፍ"], LISTS), "1. ወተት\n2. ለልጄ ሶስተኛ ክፍል መጽሐፍ")
        self.assertEqual(text(["አንደኛ ወተት", "ሁለተኛ የአምስተኛ ልጅ ልብስ"], LISTS), "1. ወተት\n2. የአምስተኛ ልጅ ልብስ")
        self.assertEqual(text(["አንደኛ ወተት", "ዋጋው ውድ ነው ሁለተኛ እንዳትገዛ"], LISTS), "አንደኛ ወተት ዋጋው ውድ ነው ሁለተኛ እንዳትገዛ")
        self.assertIsNone(extras.ordinal_value("በ7ኛ"))
        self.assertFalse(extras.resembles("የአምስተኛ", 5))
        self.assertFalse(extras.resembles("አራተኛ", 5))

    def test_misheard_ordinals(self):
        self.assertEqual(text(["አንደኛ ምስር ወጥ", "ሁለተኛ ድንች ወጡ", "ሶስተኛ ቀይ ስር",
                               "አራተኛ አልጫ 5ምኛ ክክ ወጥ ስድስኛ ድንች ሰ7ኛ ቀይ ስር ስምንኛ ሩዝ"], LISTS),
                         "1. ምስር ወጥ\n2. ድንች ወጡ\n3. ቀይ ስር\n4. አልጫ\n5. ክክ ወጥ\n6. ድንች\n7. ቀይ ስር\n8. ሩዝ")
        self.assertEqual(text(["አንደኛ ወተት", "ሁለኛ ዳቦ", "ሶስኛ ስኳር", "4ተኛ ሻይ", "5ምኛ ቡና"], LISTS),
                         "1. ወተት\n2. ዳቦ\n3. ስኳር\n4. ሻይ\n5. ቡና")

    def test_list_past_ten(self):
        got = text(["አንደኛ ዱቄት", "ሁለተኛ ዳቦ", "ሶስተኛ እንጀራ", "አራተኛ ምስር", "አምስተኛ አልጫ", "ስድስተኛ ዱቄት", "ሰባተኛ እንቁላል",
                    "ስምንተኛ ሻማ", "ዘጠነኛ ሻማ አ0ኛ ዱቄት 11ኛ ሊጥ 2ኛ ማንሻ"], LISTS)
        self.assertEqual(got.split("\n")[-4:], ["9. ሻማ", "10. ዱቄት", "11. ሊጥ", "12. ማንሻ"])
        self.assertEqual(text(["አንደኛ ወተት", "ሁለተኛ ዳቦ", "ሶስተኛ ሻይ 2ኛ ደረጃ"], LISTS), "1. ወተት\n2. ዳቦ\n3. ሻይ 2ኛ ደረጃ")

    def test_list_waits_for_the_second_item(self):
        self.assertEqual(text(["አንደኛ ወተት"], LISTS), "አንደኛ ወተት")
        self.assertEqual(text(["ሁለተኛ እንዳታደርገው"], LISTS), "ሁለተኛ እንዳታደርገው")

    def test_ordinary_ordinals_stay(self):
        self.assertEqual(text(["አንደኛ ደረጃ ትምህርት ቤት", "ሁለተኛ ደረጃ ትምህርት ቤት"], LISTS),
                         "አንደኛ ደረጃ ትምህርት ቤት ሁለተኛ ደረጃ ትምህርት ቤት")
        self.assertEqual(text(["ልጄ አንደኛ ወጣች", "እሱ ሁለተኛ ወጣ"], LISTS), "ልጄ አንደኛ ወጣች እሱ ሁለተኛ ወጣ")
        self.assertEqual(text(["አንደኛ ሁለተኛ ሦስተኛ"], LISTS), "አንደኛ ሁለተኛ ሦስተኛ")

    def test_list_past_ten_and_undo(self):
        names = ["አንደኛ", "ሁለተኛ", "ሦስተኛ", "አራተኛ", "አምስተኛ", "ስድስተኛ", "ሰባተኛ", "ስምንተኛ", "ዘጠነኛ", "አስረኛ", "አስራ አንደኛ"]
        alts = {}
        result = text([n + " ነገር" for n in names], LISTS, alts)
        self.assertTrue(result.startswith("1. ነገር\n2. ነገር"), result)
        self.assertTrue(result.endswith("9. ነገር\n10. ነገር\n11. ነገር"), result)
        self.assertEqual(alts["2."], ["ሁለተኛ"])

    def test_two_lists(self):
        self.assertEqual(text(["አንደኛ ወተት", "ሁለተኛ ዳቦ።", "ሌላ ዝርዝር።", "አንደኛ መኪና", "ሁለተኛ ቤት"], LISTS),
                         "1. ወተት\n2. ዳቦ። ሌላ ዝርዝር።\n1. መኪና\n2. ቤት")


class Numbers(unittest.TestCase):
    def test_existing_behaviour(self):
        self.assertEqual(finish_phrase("ሁለት መቶ ሰዎች አራት ነጥብ", {}), "200 ሰዎች።")
        self.assertEqual(process("ሁለት መቶ ሃምሳ"), "250")
        self.assertEqual(process("አንድ ሰው"), "አንድ ሰው")
        self.assertEqual(process("ሁለት መቶ ሃምሳ አራት ነጥብ"), "250።")

    def test_large_numbers(self):
        for heard, right in [
            ("አንድ ሚሊዮን ሶስት መቶ ሺህ ብር", "1,300,000 ብር"), ("አንድ ሚሊዮን 300 ሺ ብር", "1,300,000 ብር"),
            ("አ ሚሊዮን 340 ሺ ብር", "1,340,000 ብር"), ("1 ሚሊዮን 300 ሺህ", "1,300,000"), ("300 ሺ", "300,000"),
            ("300 ሽ", "300,000"), ("10 ሺ 300 ብር", "10,300 ብር"), ("አስር ሺ ሶስት መቶ ብር", "10,300 ብር"),
            ("በ10 ሺ ብር", "በ10,000 ብር"), ("ሁለት ሺ 17", "2017"), ("ሁለት ሚሊየን", "2,000,000"),
            ("አ ሚሊዮን 340 ብር", "1,000,000 340 ብር"),
            ("10 300 ብር", "10,300 ብር"), ("በ10 300 ብር", "በ10,300 ብር"), ("አስር ሶስት መቶ ብር", "10,300 ብር"),
            ("100 200 ሰው", "100 200 ሰው"), ("11 234 567", "11 234 567"), ("2010 300", "2010 300"),
            ("ለ1985 ዓመተ ምህረት", "ለ1985 ዓመተ ምህረት"), ("1985", "1985"), ("007", "007"), ("ሽ አለ", "ሽ አለ"),
            ("አ ብሎ", "አ ብሎ"),
        ]:
            self.assertEqual(process(heard), right, heard)

    def test_amounts_to_choose_from(self):
        alts = {}
        self.assertEqual(text(["ግን አ ሚሊዮን 340 ብር"], options(), alts), "ግን 1,000,000 340 ብር")
        self.assertEqual(alts["1,000,000 340"], ["1,340,000", "1,000,340"])

    def test_amounts_with_zeros_missing(self):
        for heard, right in [
            ("1 ሚሊን 250 00 በር ተመድቧል", "1,250,000 ብር ተመድቧል"), ("250 00 ብር", "250,000 ብር"),
            ("8 50 ሚሊዮን ብር", "850,000,000 ብር"), ("ስ826 00 130 ብር", "826,130 ብር"), ("ስ826 ብር", "826 ብር"),
            ("1 00 00 ብር", "1,000,000 ብር"), ("አንድ ሚሊዮን 250000 ብር", "1,250,000 ብር"),
            ("10 00 ሰዓት", "10 00 ሰዓት"), ("09 250 00", "09 250 00"), ("25000 ብር", "25000 ብር"), ("5 በር", "5 በር"),
            ("490 81", "490 81"),
        ]:
            self.assertEqual(text([heard], options()), right, heard)
        alts = {}
        text(["250 00 ብር"], options(), alts)
        self.assertEqual(alts["250,000"], ["250 00"])
        for heard, choices in [("አንድ ሚሊዮን 25000 ብር", ["1,250,000", "1,025,000"]),
                               ("3 ሚሊዮን 4900 ብር", ["3,490,000", "3,004,900"]), ("490 81 ብር", ["490,081"])]:
            alts = {}
            first = text([heard], options(), alts).rsplit(" ", 1)[0]
            self.assertEqual(alts[first], choices, heard)
        alts = {}
        self.assertEqual(text(["አንድ ሚሊዮን", "25000 ብር"], options(), alts), "1,000,000 25000 ብር")
        self.assertEqual(alts["1,000,000 25000"], ["1,250,000", "1,025,000"])
        alts = {}
        text(["10 300 ብር"], options(), alts)
        self.assertEqual(alts["10,300"], ["10 300"])

    def test_large_number_with_a_pause(self):
        self.assertEqual(text(["ዋጋው አንድ ሚሊዮን", "ሶስት መቶ ሺ ብር ነው"], options()), "ዋጋው 1,300,000 ብር ነው")
        self.assertEqual(text(["ሁለት ሚሊዮን", "አምስት መቶ ብር"], options()), "2,000,000 500 ብር")
        self.assertEqual(text(["አምስት ሺ", "ሁለት ሺ"], options()), "5000 2000")

    def test_breath_after_thousands(self):
        for phrases in (["2,894,000 180 ብር"], ["2,894,000", "180 ብር"]):
            self.assertEqual(text(phrases, options()), "2,894,180 ብር")
        self.assertEqual(text(["8,890,000", "107 ብር"], options()), "8,890,107 ብር")
        self.assertEqual(text(["ህዝቡ 40,000", "200 ሰው መጣ"], options()), "ህዝቡ 40,000 200 ሰው መጣ")

    def test_numbers_half_in_digits(self):
        for heard, right in [("ሰ7ኛ", "ሰባተኛ"), ("5ምኛ", "አምስተኛ"), ("4ተኛ", "አራተኛ"), ("5ምስት", "አምስት"), ("ሰ7ት", "ሰባት"),
                             ("7ኛ", "7ኛ"), ("5ቱ", "5ቱ"), ("በ7ኛ", "በ7ኛ"), ("ለ2ኛ", "ለ2ኛ"), ("አ4", "አ4"), ("7", "7"),
                             ("25ኛ", "25ኛ"), ("ሃያ 5ምስት", "25")]:
            self.assertEqual(process(heard), right, heard)

    def test_marks_stay_with_numbers(self):
        self.assertEqual(process("ዋጋው ሁለት መቶ ሃምሳ ብር ነው አራት ነጥብ"), "ዋጋው 250 ብር ነው።")
        self.assertEqual(numbers_to_digits("ሁለት መቶ።"), "200።")


class AutoPunctuation(unittest.TestCase):
    def dictate(self, phrases, **change):
        cfg = options(auto_punctuation=True, **change)
        return text(phrases, cfg)

    def test_full_stops(self):
        self.assertEqual(self.dictate(["ነገ ወደ ሥራ እንሄዳለን", "ስብሰባው በጣም ጥሩ ነበር"]), "ነገ ወደ ሥራ እንሄዳለን። ስብሰባው በጣም ጥሩ ነበር።")
        self.assertEqual(self.dictate(["ሁሉም ሰው የማይመጣ ከሆነ", "ፕሮግራሙን ማዛወር እንችላለን"]),
                         "ሁሉም ሰው የማይመጣ ከሆነ ፕሮግራሙን ማዛወር እንችላለን።")
        self.assertEqual(self.dictate(["የእቃ ዝርዝር", "ዳቦ", "1,250,000 ብር"]), "የእቃ ዝርዝር ዳቦ 1,250,000 ብር")

    def test_questions(self):
        self.assertEqual(self.dictate(["ስብሰባው መቼ ነው"]), "ስብሰባው መቼ ነው?")
        self.assertEqual(self.dictate(["ስምህ ማን ነው", "የት ትሄዳለህ"]), "ስምህ ማን ነው? የት ትሄዳለህ?")
        self.assertNotIn("?", self.dictate(["ምን እንደሆነ አላውቅም"]))

    def test_without_spoken_punctuation(self):
        self.assertEqual(self.dictate(["ነገ ወደ ሥራ እንሄዳለን"], voice_commands=False), "ነገ ወደ ሥራ እንሄዳለን።")

    def test_spoken_mark_wins(self):
        self.assertEqual(self.dictate(["እሱ ወደ ቤት ሄዷል", "የጥያቄ ምልክት"]), "እሱ ወደ ቤት ሄዷል?")
        self.assertEqual(self.dictate(["ስብሰባው ጥሩ ነበር", "አራት ነጥብ"]), "ስብሰባው ጥሩ ነበር።")

    def test_never_two_marks(self):
        self.assertEqual(self.dictate(["ዛሬ ታውቀዋለህ?", "ዳቦ"]), "ዛሬ ታውቀዋለህ? ዳቦ")
        self.assertEqual(with_mark("ታውቀዋለህ?", "።"), "ታውቀዋለህ።")

    def test_pause_inside_a_phrase(self):
        committed = ["ስብሰባው ጥሩ ነበር ነገ እንሄዳለን"]
        autopunct.apply(committed, [False, False, True, False], at_pause=True)
        self.assertEqual(committed[0], "ስብሰባው ጥሩ ነበር። ነገ እንሄዳለን።")

    def test_cut_phrase_gets_its_mark_later(self):
        committed = ["ስብሰባው ጥሩ ነበር"]
        self.assertFalse(autopunct.apply(committed, [], at_pause=False))
        committed.append("ነገ እንሄዳለን")
        autopunct.apply(committed, [], at_pause=True, gap_before_s=0.5, previous_was_cut=True)
        self.assertEqual(" ".join(committed), "ስብሰባው ጥሩ ነበር። ነገ እንሄዳለን።")

    def test_words_that_end_sentences(self):
        for word in ["ነው", "ነበር", "አለ", "ይችላል", "እፈልጋለሁ", "የለም", "ናቸው"]:
            self.assertTrue(autopunct.closes(word), word)
        for word in ["ከሆነ", "ስለዚህ", "እና", "ቤት", "ሄዶ", "ሲመጣ", "ዳቦ", "ብር", "እንደሆነ", "25", "1."]:
            self.assertFalse(autopunct.closes(word), word)


class Dictionary(unittest.TestCase):
    def test_added_words(self):
        from textproc import autocorrect, is_known_word, lexicon, suggest
        lex = lexicon()
        for word in ["ይዤ", "ይዣለሁ", "ይዣቸው", "ይዤው", "ተጉዣለሁ", "አዝዣለሁ", "ጋብዤ", "ረዥም", "ግብዣ"]:
            self.assertTrue(word in lex or is_known_word(word), word)
            self.assertEqual(autocorrect(word)[0], word, word)
        self.assertIn("ይዣቸው", suggest("ይዛቸው"))
        self.assertIn("ይዣለሁ", suggest("ይዛለሁ"))
        self.assertIn("ይዤ", suggest("ይዜ"))
        self.assertEqual(autocorrect("ይዛቸው")[0], "ይዛቸው")       # a real word too


class NumberCues(unittest.TestCase):
    """Numbers in real recordings, from the probabilities the model gave (Amharic Notes fixtures)."""
    FIXTURE = os.path.join(HERE, "fixtures", "numbers.json")

    @classmethod
    def setUpClass(cls):
        import numpy as np
        import numbercues
        cls.np, cls.nc = np, numbercues
        cls.data = json.load(open(cls.FIXTURE, encoding="utf-8"))
        vocab = json.load(open(os.path.join(HERE, "fixtures", "vocab.json"), encoding="utf-8"))
        cls.id2tok = {v: k for k, v in vocab.items()}
        cls.blank = vocab.get("[PAD]", vocab.get("<pad>"))
        cls.delim = vocab.get("|")

    def probs(self, frames):
        v = max(self.id2tok) + 1
        p = self.np.full((len(frames), v), 1e-12 / v)
        for t, frame in enumerate(frames):
            if not frame:
                p[t, self.blank] = 1.0
            for k in range(0, len(frame), 2):
                p[t, int(frame[k])] = frame[k + 1]
        return p

    def heard(self, frames, mended=True):
        probs = self.probs(frames)
        words, alts = self.nc.mend_greedy(probs, self.id2tok, self.blank, self.delim, 0.04, mend=mended)
        return words, alts

    def test_long_amounts(self):
        for note in self.data["notes"]:
            words, _ = self.heard(note["frames"])
            got = finish_phrase(" ".join(words), {})
            for part in note["amount"].split(" "):
                self.assertIn(part, got, f"{note['amount']}: {got}")

    def test_other_speakers(self):
        changed = 0
        for clip in self.data["fleurs"]:
            before, _ = self.heard(clip["frames"], mended=False)
            after, _ = self.heard(clip["frames"])
            if before == after:
                continue
            for word in after:
                if word in before:
                    continue
                changed += 1
                digits = "".join(c for c in word if "0" <= c <= "9")
                self.assertIn(digits, clip["text"].replace(",", ""), f"{word} in {clip['text']}")
        self.assertGreater(changed, 12)


if __name__ == "__main__":
    unittest.main()
