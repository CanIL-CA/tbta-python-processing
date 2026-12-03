import tempfile
import unittest
from pathlib import Path
from tbta_analyze_edits import (VerseRef, compare_verses, export_file, get_params, import_file,
                                PARAM_INPUT_PATH_NEW, PARAM_INPUT_PATH_OLD, PARAM_KEEP_MARKERS, PARAM_OUTPUT_PATH)

TEST_DOCS = Path(__file__).parent / 'test_docs' / 'analyze_edits'


def import_test_doc(file_name: str, keep_markers=True):
    return import_file(TEST_DOCS / file_name, keep_markers)


class TestGetParams(unittest.TestCase):

    def setUp(self):
        self.old = str(TEST_DOCS / 'Ibwe - 2 Corinthians unedited.SFM')
        self.new = str(TEST_DOCS / 'Ibwe - 2 Corinthians edited.SFM')

    def assertParams(self, argv, keep_markers):
        params = get_params(['tbta_analyze_edits.exe', *argv])
        self.assertEqual(params[PARAM_INPUT_PATH_OLD], Path(self.old))
        self.assertEqual(params[PARAM_INPUT_PATH_NEW], Path(self.new))
        self.assertEqual(params[PARAM_KEEP_MARKERS], keep_markers)

    def test_no_flag(self):
        self.assertParams([self.old, self.new], keep_markers=False)

    def test_markers_flag_first(self):
        self.assertParams(['-m', self.old, self.new], keep_markers=True)

    def test_markers_flag_between(self):
        self.assertParams([self.old, '-m', self.new], keep_markers=True)

    def test_markers_flag_last_uppercase(self):
        self.assertParams([self.old, self.new, '-M'], keep_markers=True)


class TestImportByLine(unittest.TestCase):
    """The original import, used when the -m flag is not given."""

    def test_acts(self):
        old = import_test_doc('Ibwe - Acts 1.SFM', keep_markers=False)
        new = import_test_doc('45ACTATW_Ibwe.SFM', keep_markers=False)
        self.assertEqual(set(old), {VerseRef(1, v) for v in range(1, 27)})
        self.assertEqual(set(old), set(new))
        self.assertEqual(new[VerseRef(1, 1)], 'Tiupilus nang tahurmat, di kitab nang panambaian nang ulun tulis, ulun mangisahakan samunyaan nang bamula digawi Nabi Isa wan samunyaan nang bamula dicaramahakan-Nya.')
        diffs = compare_verses(old, new)
        self.assertEqual(len(diffs), 203)
        self.assertEqual([(diff, len(occurrences)) for diff, occurrences in diffs[:2]], [(',->', 9), ('->sudah', 4)])

    def test_footnote_on_own_line_added_to_verse_without_markers(self):
        verses = import_test_doc('Ibwe - Matthew.SFM', keep_markers=False)
        self.assertEqual(len(verses), 1069)
        self.assertEqual(verses[VerseRef(1, 1)], "Silsilah ngini adalah silsilah Isa Al Masih. Nabi Isa tu juriat Daud <<, nang raja di nagri Israil,>> wan juriat Nabi Ibrahim <<, nang padatuannya juriat Nabi Yakub>>. Catatan kaki: Ucapan 'Al Masih' dalam bahasa Yunani mahirip lawan ucapan 'Al Masih' dalam bahasa Ibrani. Ucapan ngini baarti 'urang nang diurapi ulih Allah gasan jadi pamimpin nang manyalamatakan umat-Nya'.")

    def test_verses_not_at_line_start_are_not_found(self):
        # This is why the -m flag exists
        verses = import_test_doc('Ibwe - 2 Corinthians unedited.SFM', keep_markers=False)
        self.assertEqual(verses, {})


class SfmTextTestCase(unittest.TestCase):
    """Tests that import small pieces of SFM text, written to a temporary file."""

    def import_text(self, text: str):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'test.SFM'
            path.write_text(text, encoding='utf-8')
            return import_file(path, keep_markers=True)

    def test_verses_on_separate_lines(self):
        verses = self.import_text('\\c 1\n\\p\n\\v 1 First verse.\n\\p\n\\v 2 Second verse.\n')
        self.assertEqual(verses[VerseRef(1, 1)], 'First verse. \\p')
        self.assertEqual(verses[VerseRef(1, 2)], 'Second verse.')

    def test_multiple_verses_on_one_line(self):
        verses = self.import_text('\\c 1\n\\p \\v 1 First verse.\\v 2 Second verse. \\v 3 Third verse.\n')
        self.assertEqual(verses[VerseRef(1, 1)], 'First verse.')
        self.assertEqual(verses[VerseRef(1, 2)], 'Second verse.')
        self.assertEqual(verses[VerseRef(1, 3)], 'Third verse.')

    def test_verse_split_across_lines(self):
        verses = self.import_text('\\c 1\n\\v 1 Start of verse,\n\\q1 middle of verse,\n\\q2 end of verse.\n')
        self.assertEqual(verses[VerseRef(1, 1)], 'Start of verse, \\q1 middle of verse, \\q2 end of verse.')

    def test_chapter_marker_mid_line(self):
        verses = self.import_text('\\c 1 \\v 1 Last verse of chapter 1. \\c 2 \\v 1 First verse of chapter 2.')
        self.assertEqual(verses[VerseRef(1, 1)], 'Last verse of chapter 1.')
        self.assertEqual(verses[VerseRef(2, 1)], 'First verse of chapter 2.')

    def test_footnote_inline_stays_in_verse(self):
        verses = self.import_text('\\c 1\n\\v 1 Some text \\f + \\fr 1:1 \\ft A note. \\f* more text.\\v 2 Next.')
        self.assertEqual(verses[VerseRef(1, 1)], 'Some text \\f + \\fr 1:1 \\ft A note. \\f* more text.')

    def test_footnote_on_own_line_stays_in_verse(self):
        verses = self.import_text('\\c 1\n\\v 1 Some text.\n\\f + \\fr 1:1 \\ft A note.\\f*\n\\v 2 Next.')
        self.assertEqual(verses[VerseRef(1, 1)], 'Some text. \\f + \\fr 1:1 \\ft A note.\\f*')

    def test_heading_goes_with_previous_verse(self):
        verses = self.import_text('\\c 1\n\\p \\v 1 Verse one.\n\\s1 A heading \n\\p \\v 2 Verse two.')
        self.assertEqual(verses[VerseRef(1, 1)], 'Verse one. \\s1 A heading \\p')

    def test_text_before_first_verse(self):
        verses = self.import_text('\\id GEN\n\\mt1 Title\n\\c 1\n\\s1 Heading\n\\p\n\\v 1 Verse one.\n\\c 2\n\\v 1 Verse one.')
        self.assertEqual(verses[VerseRef(0, 0)], '\\id GEN \\mt1 Title')
        self.assertEqual(verses[VerseRef(1, 0)], '\\s1 Heading \\p')
        self.assertNotIn(VerseRef(2, 0), verses)

    def test_whitespace_collapsed(self):
        verses = self.import_text('\\c 1\r\n\\v 1   Lots   of\r\n\r\n   space.   \r\n\\v 2 Next.')
        self.assertEqual(verses[VerseRef(1, 1)], 'Lots of space.')

    def test_no_space_after_verse_number(self):
        verses = self.import_text('\\c 1\n\\v 8Lantaran itu.\\v 9 Next.')
        self.assertEqual(verses[VerseRef(1, 8)], 'Lantaran itu.')
        self.assertEqual(verses[VerseRef(1, 9)], 'Next.')

    def test_empty_verse_not_included(self):
        verses = self.import_text('\\c 1\n\\v 1 Verse one.\n\\v 2\n\\v 3 Verse three.')
        self.assertNotIn(VerseRef(1, 2), verses)
        self.assertEqual(verses[VerseRef(1, 3)], 'Verse three.')

    def test_repeated_verse_number_is_joined(self):
        verses = self.import_text('\\c 1\n\\v 1 First part.\n\\v 1 Second part.')
        self.assertEqual(verses[VerseRef(1, 1)], 'First part. Second part.')

    def test_utf8_bom(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'test.SFM'
            path.write_text('\\id GEN\n\\c 1\n\\v 1 Verse one.', encoding='utf-8-sig')
            verses = import_file(path, keep_markers=True)
        self.assertEqual(verses[VerseRef(1, 1)], 'Verse one.')


class TestIbwe2Corinthians(unittest.TestCase):
    """Verses mostly follow a paragraph marker on the same line, with several verses per line and inline footnotes."""

    @classmethod
    def setUpClass(cls):
        cls.old = import_test_doc('Ibwe - 2 Corinthians unedited.SFM')
        cls.new = import_test_doc('Ibwe - 2 Corinthians edited.SFM')

    def count_verses(self, verses):
        return sum(1 for ref in verses if ref.verse != 0)

    def test_verse_counts(self):
        self.assertEqual(self.count_verses(self.old), 257)
        self.assertEqual(self.count_verses(self.new), 257)

    def test_same_verses_in_both(self):
        self.assertEqual(set(self.old), set(self.new))

    def test_chapters(self):
        self.assertEqual({ref.chapter for ref in self.old}, set(range(14)))

    def test_header(self):
        self.assertEqual(self.old[VerseRef(0, 0)], '\\id 2CO \\mt1 Ibwe - Copy')
        self.assertEqual(self.old[VerseRef(1, 0)], '\\s1 Salam matan Paulus \\po')

    def test_verse_after_paragraph_marker(self):
        self.assertTrue(self.old[VerseRef(1, 1)].startswith('Surat ini ditulis ulih Paulus,'))
        self.assertTrue(self.old[VerseRef(1, 1)].endswith('di samunyaan Ahaya. \\po'))

    def test_verse_in_middle_of_line(self):
        self.assertEqual(self.old[VerseRef(1, 5)], 'Sama kaya Kristus maalami banyak pandaritaan, kita jua maalaminya. Kaya itu jua, Allah tatarusan manguatakan kita malalui Kristus.')

    def test_inline_footnote(self):
        self.assertEqual(self.old[VerseRef(1, 14)], 'Wayahini ini bubuhan ikam banar sudah mamahami sapalih ucapanku, bahuwa himung ikam ka kami sama kaya himung kami ka bubuhan ikam wayah Tuhan Isa \\f + \\fr 1:14 \\ft dalam babarapa naskah bahari tatulis \\fqa Tuhan kita Isa. \\f* taka pulang. \\p')

    def test_heading_with_previous_verse(self):
        self.assertTrue(self.old[VerseRef(1, 11)].endswith('lawan kami. \\s1 Pambilaan Diri Paulus lawan Tuduhan palsu \\p'))

    def test_no_space_after_verse_number(self):
        self.assertTrue(self.new[VerseRef(2, 8)].startswith('Lantaran itu, aku minta'))
        self.assertTrue(self.new[VerseRef(11, 11)].startswith('Kanapa maka aku kada handak'))

    def test_last_verse(self):
        self.assertEqual(self.old[VerseRef(13, 14)], 'Muga-muga kamurahan hati Tuhan Isa Kristus wan sayang matan Allah mairingi bubuhan ikam samunyaan. Muga-muga Ruh Kudus tatarusan basama bubuhan ikam samunyaan.')

    def test_compare_most_frequent(self):
        diffs = compare_verses(self.old, self.new)
        self.assertEqual([(diff, len(occurrences)) for diff, occurrences in diffs[:3]],
                         [('Kristus->Al Masih', 48), ('handak->pacangan', 37), ('itu->nitu', 27)])
        self.assertEqual(diffs[0][1][0].ref, VerseRef(1, 1))

    def test_compare_marker_change(self):
        diffs = dict(compare_verses(self.old, self.new))
        self.assertIn('\\q1->\\a', diffs)
        occurrence = diffs['\\q1->\\a'][0]
        self.assertEqual(occurrence.ref, VerseRef(6, 2))
        self.assertEqual(tuple(occurrence.old), (26, 29))
        self.assertEqual(tuple(occurrence.new), (26, 28))

    def test_compare_header_change(self):
        diffs = dict(compare_verses(self.old, self.new))
        self.assertEqual([occurrence.ref for occurrence in diffs['- Copy->']], [VerseRef(0, 0)])

    def test_export(self):
        diffs = compare_verses(self.old, self.new)
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / 'AnalysisOfEdits.txt'
            export_file(diffs, {PARAM_OUTPUT_PATH: output_path})
            lines = output_path.read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(lines), len(diffs) * 2)
        self.assertEqual(lines[0], 'Kristus->Al Masih')
        self.assertTrue(lines[1].startswith('48;1:1,'))


if __name__ == '__main__':
    unittest.main()
