import tempfile
import unittest
import unittest.mock
from pathlib import Path
from unicodedata import normalize

from docx import Document
from docx.shared import RGBColor

from tbta_export_to_table import (VERSE_REF, VERSE_TEXT, PARAM_COMPARE, PARAM_NOTES_COLUMN, PARAM_OUTPUT_PATH,
                                  calculate_columns, compare_text, export_table, import_text, split_verse_sentences)

TEST_DOCS = Path(__file__).parent / 'test_docs' / 'export_to_word'

TWO_LANGUAGES = '''Genesis 44:1
English: Title: Joseph's cup. Then Joseph spoke. Joseph told him, “Fill the bags.”
Ibwe: Judul: Cangkir Yusup. Lalu Yusup bapandir.

Genesis 44:2
English:
Ibwe: Lalu buati ja ikam cangkirku.
'''


def nfc(text: str):
    # The Gichuka test file writes letters like 'ĩ' as 'i' plus a combining tilde, so normalize before comparing
    return normalize('NFC', text)


def find_verse(verses, ref):
    return next(verse[VERSE_TEXT] for verse in verses if verse[VERSE_REF] == ref)


def make_params(output_path: Path, notes=False, compare=False):
    return {
        PARAM_OUTPUT_PATH: output_path,
        PARAM_NOTES_COLUMN: notes,
        PARAM_COMPARE: compare,
    }


class TempDirTestCase(unittest.TestCase):

    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp_dir = Path(temp_dir.name)

    def import_snippet(self, text: str):
        path = self.temp_dir / 'snippet.txt'
        path.write_text(text, encoding='utf-8-sig')
        return import_text(path)

    def export_and_read_table(self, verses, language_names, **param_flags):
        output_path = self.temp_dir / 'output.docx'
        self.assertTrue(export_table(verses, language_names, make_params(output_path, **param_flags)))
        return Document(str(output_path)).tables[0]


class TestImport(TempDirTestCase):

    def test_snippet(self):
        verses, language_names = self.import_snippet(TWO_LANGUAGES)
        self.assertEqual(language_names, ['English', 'Ibwe'])
        self.assertEqual([verse[VERSE_REF] for verse in verses], ['Genesis 44:1', 'Genesis 44:2'])
        self.assertEqual(find_verse(verses, 'Genesis 44:1')['Ibwe'], 'Judul: Cangkir Yusup. Lalu Yusup bapandir.')

    def test_text_containing_colon_keeps_whole_text(self):
        verses, _ = self.import_snippet(TWO_LANGUAGES)
        self.assertEqual(find_verse(verses, 'Genesis 44:1')['English'], 'Title: Joseph\'s cup. Then Joseph spoke. Joseph told him, “Fill the bags.”')

    def test_empty_text(self):
        verses, _ = self.import_snippet(TWO_LANGUAGES)
        self.assertEqual(find_verse(verses, 'Genesis 44:2'), {'English': '', 'Ibwe': 'Lalu buati ja ikam cangkirku.'})

    def test_gichuka_differences(self):
        verses, language_names = import_text(TEST_DOCS / 'Gichuka Differences.txt')
        self.assertEqual(language_names, ['English', 'Old Gichuka', 'New Gichuka'])
        self.assertEqual(len(verses), 30)
        self.assertEqual(verses[0][VERSE_REF], 'Ruthu 1:1')
        self.assertEqual(nfc(verses[-1][VERSE_REF]), nfc('Kĩambĩrĩria 5:30'))
        # Every verse has all three languages
        self.assertTrue(all(list(verse[VERSE_TEXT]) == language_names for verse in verses))
        # Some English texts are empty
        self.assertEqual(find_verse(verses, 'Nthumo 4:7')['English'], '')
        self.assertTrue(find_verse(verses, 'Nthumo 4:7')['New Gichuka'])

    def test_ibwe_differences(self):
        verses, language_names = import_text(TEST_DOCS / 'Ibwe Differences.txt')
        self.assertEqual(language_names, ['English', 'Old Ibwe', 'New Ibwe'])
        self.assertEqual(len(verses), 19)
        self.assertEqual(verses[0][VERSE_REF], 'Markus 1:19')
        self.assertEqual(verses[-1][VERSE_REF], 'Kajadian 13:1')
        self.assertTrue(find_verse(verses, 'Markus 1:19')['English'].startswith('Then Jesus continued walking'))


class TestSplitSentences(TempDirTestCase):

    def test_split(self):
        verses, _ = self.import_snippet(TWO_LANGUAGES)
        rows = list(split_verse_sentences(verses))
        self.assertEqual([row[VERSE_REF] for row in rows], [
            'Genesis 44:1', 'Genesis 44:1:1', 'Genesis 44:1:2', 'Genesis 44:1:3',
            'Genesis 44:2', 'Genesis 44:2:1',
        ])
        # The full verse comes first
        self.assertEqual(rows[0][VERSE_TEXT], verses[0][VERSE_TEXT])
        self.assertEqual(rows[1][VERSE_TEXT], {'English': 'Title: Joseph\'s cup.', 'Ibwe': 'Judul: Cangkir Yusup.'})
        # Closing punctuation stays with its sentence
        self.assertEqual(rows[3][VERSE_TEXT]['English'], 'Joseph told him, “Fill the bags.”')

    def test_fewer_sentences_padded_with_empty_text(self):
        verses, _ = self.import_snippet(TWO_LANGUAGES)
        rows = list(split_verse_sentences(verses))
        self.assertEqual(rows[3][VERSE_TEXT]['Ibwe'], '')
        self.assertEqual(rows[5][VERSE_TEXT], {'English': '', 'Ibwe': 'Lalu buati ja ikam cangkirku.'})


class TestCompare(unittest.TestCase):

    def test_word_changed(self):
        verses, _ = import_text(TEST_DOCS / 'Gichuka Differences.txt')
        verse = find_verse(verses, 'Ruthu 2:9')
        old_runs, new_runs = compare_text(verse['Old Gichuka'], verse['New Gichuka'])

        self.assertEqual([{**run, 'text': nfc(run['text'])} for run in old_runs if run.get('bold')],
                         [{'text': nfc('matĩgakũbũrũrie'), 'bold': True, 'red': True}])
        self.assertEqual([{**run, 'text': nfc(run['text'])} for run in new_runs if run.get('bold')],
                         [{'text': nfc('matĩgakũrũthĩre ũntũ'), 'bold': True, 'red': True}])
        # All the runs together make up the original text
        self.assertEqual(''.join(run['text'] for run in old_runs), verse['Old Gichuka'])
        self.assertEqual(''.join(run['text'] for run in new_runs), verse['New Gichuka'])

    def test_words_added(self):
        verses, _ = import_text(TEST_DOCS / 'Ibwe Differences.txt')
        verse = find_verse(verses, 'Markus 1:19')
        old_runs, new_runs = compare_text(verse['Old Ibwe'], verse['New Ibwe'])

        self.assertEqual([run for run in old_runs if run.get('bold')], [])
        self.assertEqual([run['text'] for run in new_runs if run.get('bold')], ['tu ', 'tu '])
        self.assertEqual(''.join(run['text'] for run in new_runs), verse['New Ibwe'])

    def test_no_changes(self):
        old_runs, new_runs = compare_text('Same text.', 'Same text.')
        self.assertEqual(old_runs, [{'text': 'Same text.'}])
        self.assertEqual(new_runs, [{'text': 'Same text.'}])


class TestColumns(unittest.TestCase):

    def test_one_language(self):
        self.assertEqual(calculate_columns(['English'], {PARAM_NOTES_COLUMN: False}), (['Verse', 'English'], [3, 15]))

    def test_two_languages(self):
        self.assertEqual(calculate_columns(['English', 'Ibwe'], {PARAM_NOTES_COLUMN: False}), (['Verse', 'English', 'Ibwe'], [3, 10, 10]))

    def test_two_languages_with_notes(self):
        self.assertEqual(calculate_columns(['English', 'Ibwe'], {PARAM_NOTES_COLUMN: True}), (['Verse', 'English', 'Ibwe', 'Notes'], [3, 8.5, 8.5, 4]))

    def test_three_languages(self):
        self.assertEqual(calculate_columns(['English', 'Old', 'New'], {PARAM_NOTES_COLUMN: False}), (['Verse', 'English', 'Old', 'New'], [3, 7, 7, 7]))

    def test_three_languages_with_notes(self):
        self.assertEqual(calculate_columns(['English', 'Old', 'New'], {PARAM_NOTES_COLUMN: True}), (['Verse', 'English', 'Old', 'New', 'Notes'], [2.5, 6, 6, 6, 3]))


class TestExportTable(TempDirTestCase):

    def test_two_languages(self):
        verses, language_names = self.import_snippet(TWO_LANGUAGES)
        table = self.export_and_read_table(verses, language_names)

        self.assertEqual(len(table.rows), 3)
        self.assertEqual([cell.text for cell in table.rows[0].cells], ['Verse', 'English', 'Ibwe'])
        self.assertEqual([cell.text for cell in table.rows[2].cells], ['Genesis 44:2', '', 'Lalu buati ja ikam cangkirku.'])
        self.assertTrue(all(run.bold for run in table.rows[0].cells[1].paragraphs[0].runs))

    def test_notes_column(self):
        verses, language_names = self.import_snippet(TWO_LANGUAGES)
        table = self.export_and_read_table(verses, language_names, notes=True)

        self.assertEqual([cell.text for cell in table.rows[0].cells], ['Verse', 'English', 'Ibwe', 'Notes'])
        self.assertEqual(table.rows[1].cells[3].text, '')

    def test_split_sentences(self):
        verses, language_names = self.import_snippet(TWO_LANGUAGES)
        table = self.export_and_read_table(split_verse_sentences(verses), language_names)

        self.assertEqual([row.cells[0].text for row in table.rows], [
            'Verse', 'Genesis 44:1', 'Genesis 44:1:1', 'Genesis 44:1:2', 'Genesis 44:1:3', 'Genesis 44:2', 'Genesis 44:2:1',
        ])

    def test_compare(self):
        verses, language_names = import_text(TEST_DOCS / 'Gichuka Differences.txt')
        table = self.export_and_read_table(verses, language_names, compare=True)

        self.assertEqual(len(table.rows), 31)
        self.assertEqual([cell.text for cell in table.rows[0].cells], ['Verse', 'English', 'Old Gichuka', 'New Gichuka'])

        row = next(row for row in table.rows if row.cells[0].text == 'Ruthu 2:9')
        verse = find_verse(verses, 'Ruthu 2:9')
        self.assertEqual(row.cells[2].text, verse['Old Gichuka'])
        self.assertEqual(row.cells[3].text, verse['New Gichuka'])

        changed_runs = [run for run in row.cells[3].paragraphs[0].runs if run.bold]
        self.assertEqual([nfc(run.text) for run in changed_runs], [nfc('matĩgakũrũthĩre ũntũ')])
        self.assertEqual(changed_runs[0].font.color.rgb, RGBColor(0xFF, 0x00, 0x00))

    def test_file_open_elsewhere(self):
        # Saving to a path that can't be written to should fail gracefully rather than crash
        verses, language_names = self.import_snippet(TWO_LANGUAGES)
        output_dir = self.temp_dir / 'output.docx'
        output_dir.mkdir()
        with unittest.mock.patch('tbta_export_to_table.show_error') as show_error:
            self.assertFalse(export_table(verses, language_names, make_params(output_dir)))
        show_error.assert_called_once()


if __name__ == '__main__':
    unittest.main()
