import unittest

from pasteplain import clean_text
from pasteplain.cleaner import BIDI_CHARS, INVISIBLE_CHARS, JOINER_CHARS, SPACE_CHARS


class CleanTextTests(unittest.TestCase):
    def test_hidden_counts_controls_without_bidi(self):
        result = clean_text("a\x01b\x02")
        self.assertEqual(result.hidden, 2)
        self.assertTrue(result.dangerous)
        self.assertEqual(result.text, "ab")

    def test_original_length_counts_characters_before_cleaning(self):
        result = clean_text("é中🌱\u2026")
        self.assertEqual(result.original_length, 4)
        self.assertEqual(result.text, "é中🌱...")

    def test_keep_joiners_with_single_dash(self):
        result = clean_text("a\u200cb\u2014c\u200dd", keep_joiners=True, em_dash="single")
        self.assertEqual(result.text, "a\u200cb-c\u200dd")
        self.assertEqual(dict(result.counts), {"dashes": 1})

    def test_plain_ascii_is_untouched(self):
        text = "plain ASCII, tabs\tand\nnew\r\nlines stay.\n"
        result = clean_text(text)
        self.assertEqual(result.text, text)
        self.assertEqual(dict(result.counts), {})
        self.assertFalse(result.changed)
        self.assertEqual(result.total, 0)
        self.assertFalse(result.dangerous)
        self.assertEqual(result.summary(), "clean")
        self.assertEqual(result.original_length, len(text))

    def test_empty_text(self):
        result = clean_text("")
        self.assertEqual(result.text, "")
        self.assertFalse(result.changed)
        self.assertEqual(result.summary(), "clean")

    def test_smart_quotes(self):
        result = clean_text("\u201cIt\u2019s a \u2018test\u2019\u201d")
        self.assertEqual(result.text, "\"It's a 'test'\"")
        self.assertEqual(dict(result.counts), {"quotes": 5})
        self.assertFalse(result.dangerous)

    def test_low_and_prime_quotes(self):
        self.assertEqual(clean_text("\u201e x \u201c").text, '" x "')
        self.assertEqual(clean_text("\u201a \u201b \u2032 \u2033").text, "' ' ' \"")

    def test_dashes_default_to_double(self):
        result = clean_text("a\u2014b\u2015c\u2013d\u2012e\u2212f\u2011g\u2010h\u2043i")
        self.assertEqual(result.text, "a--b--c-d-e-f-g-h-i")
        self.assertEqual(dict(result.counts), {"dashes": 8})

    def test_dashes_single_mode(self):
        result = clean_text("a\u2014b\u2015c\u2013d", em_dash="single")
        self.assertEqual(result.text, "a-b-c-d")
        self.assertEqual(dict(result.counts), {"dashes": 3})

    def test_invalid_em_dash(self):
        with self.assertRaises(ValueError):
            clean_text("x", em_dash="triple")

    def test_non_string_raises(self):
        with self.assertRaises(TypeError):
            clean_text(b"bytes")  # type: ignore[arg-type]

    def test_all_space_separators(self):
        for ch in SPACE_CHARS:
            with self.subTest(char=hex(ord(ch))):
                result = clean_text(f"a{ch}b")
                self.assertEqual(result.text, "a b")
                self.assertEqual(dict(result.counts), {"spaces": 1})
                self.assertFalse(result.dangerous)

    def test_invisible_characters_removed(self):
        for ch in INVISIBLE_CHARS:
            with self.subTest(char=hex(ord(ch))):
                result = clean_text(f"a{ch}b")
                self.assertEqual(result.text, "ab")
                self.assertEqual(dict(result.counts), {"invisible": 1})
                self.assertFalse(result.dangerous)

    def test_bom_is_removed(self):
        result = clean_text("\ufeffhello")
        self.assertEqual(result.text, "hello")
        self.assertEqual(dict(result.counts), {"invisible": 1})

    def test_joiners_removed_by_default(self):
        for ch in JOINER_CHARS:
            with self.subTest(char=hex(ord(ch))):
                result = clean_text(f"a{ch}b")
                self.assertEqual(result.text, "ab")
                self.assertEqual(dict(result.counts), {"invisible": 1})

    def test_joiners_can_be_kept(self):
        text = "a\u200cb\u200dc"
        result = clean_text(text, keep_joiners=True)
        self.assertEqual(result.text, text)
        self.assertFalse(result.changed)

    def test_bidi_controls_removed_and_flagged(self):
        for ch in BIDI_CHARS:
            with self.subTest(char=hex(ord(ch))):
                result = clean_text(f"if (x) {{{ch} // evil\n}}")
                self.assertEqual(result.text, "if (x) { // evil\n}")
                self.assertEqual(dict(result.counts), {"bidi": 1})
                self.assertTrue(result.dangerous)
                self.assertEqual(result.hidden, 1)

    def test_trojan_source_example(self):
        # The comment looks like it ends, but the override hides code after it.
        result = clean_text("// safe \u202e } evil(); //")
        self.assertEqual(result.text, "// safe  } evil(); //")
        self.assertTrue(result.dangerous)

    def test_control_characters_removed(self):
        result = clean_text("a\x00b\x07c\x1bd\x7fe\tf\ng\rh")
        self.assertEqual(result.text, "abcde\tf\ng\rh")
        self.assertEqual(dict(result.counts), {"control": 4})
        self.assertTrue(result.dangerous)

    def test_ellipsis(self):
        result = clean_text("wait\u2026")
        self.assertEqual(result.text, "wait...")
        self.assertEqual(dict(result.counts), {"ellipsis": 1})
        self.assertFalse(result.dangerous)

    def test_summary_and_category_order(self):
        result = clean_text("\u201cHi\u201d \u2014 there\u2026 \u201cx\u201d\u00a0ok")
        self.assertEqual(result.text, '"Hi" -- there... "x" ok')
        self.assertEqual(result.total, 7)
        self.assertEqual(
            result.summary(), "7 fixes (quotes 4, dashes 1, spaces 1, ellipsis 1)"
        )
        self.assertEqual(
            list(result.counts), ["quotes", "dashes", "spaces", "ellipsis"]
        )

    def test_singular_summary(self):
        result = clean_text("it\u2019s")
        self.assertEqual(result.summary(), "1 fix (quotes 1)")

    def test_dangerous_report_includes_hidden_count(self):
        result = clean_text("a\u202eb\x00c\u2014d")
        self.assertEqual(result.hidden, 2)
        self.assertTrue(result.dangerous)
        self.assertEqual(result.summary(), "3 fixes (dashes 1, bidi 1, control 1)")

    def test_cleaning_is_idempotent(self):
        dirty = (
            "\ufeff\u201cHello\u201d \u2014 it\u2019s\u2026\u00a0fine\u200b\u202e"
            " \u2212 1\n"
        )
        first = clean_text(dirty)
        second = clean_text(first.text)
        self.assertTrue(first.changed)
        self.assertFalse(second.changed)
        self.assertEqual(second.text, first.text)
        self.assertEqual(first.text, "\"Hello\" -- it's... fine - 1\n")
        self.assertEqual(first.original_length, len(dirty))

    def test_output_has_no_mapped_characters_left(self):
        pieces = [
            "\u201c", "\u201d", "\u2018", "\u2019", "\u201a", "\u201b", "\u2032",
            "\u201e", "\u201f", "\u2033", "\u2014", "\u2015", "\u2013", "\u2012",
            "\u2212", "\u2011", "\u2010", "\u2043", "\u2026",
        ]
        pieces.extend(SPACE_CHARS)
        pieces.extend(INVISIBLE_CHARS)
        pieces.extend(BIDI_CHARS)
        pieces.extend(JOINER_CHARS)
        pieces.extend(chr(code) for code in [0x00, 0x07, 0x1B, 0x1F, 0x7F])
        dirty = "start" + "".join(pieces) + "end"
        for keep_joiners in (False, True):
            for em_dash in ("double", "single"):
                with self.subTest(keep_joiners=keep_joiners, em_dash=em_dash):
                    first = clean_text(
                        dirty, keep_joiners=keep_joiners, em_dash=em_dash
                    )
                    second = clean_text(
                        first.text, keep_joiners=keep_joiners, em_dash=em_dash
                    )
                    self.assertFalse(second.changed)
                    for ch in pieces:
                        if keep_joiners and ch in JOINER_CHARS:
                            self.assertIn(ch, first.text)
                        else:
                            self.assertNotIn(ch, first.text)


if __name__ == "__main__":
    unittest.main()
