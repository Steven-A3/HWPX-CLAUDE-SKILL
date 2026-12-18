#!/usr/bin/env python3
"""Tests for scripts/layout.py and scripts/audit_hwpx.py (Rules 14, 15, 18, 20-23)."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import layout       # noqa: E402
import audit_hwpx   # noqa: E402

TEMPLATE = os.path.join(ROOT, 'assets', 'template.hwpx')


def _header():
    return zipfile.ZipFile(TEMPLATE).read('Contents/header.xml').decode('utf-8')


class TestBreaking(unittest.TestCase):
    def test_closers_never_start_a_line(self):
        t = '가나다,라'
        self.assertFalse(layout.can_break(t, 3))      # ','
        self.assertTrue(layout.can_break(t, 4))

    def test_word_first(self):
        chars = [(c, 1000) for c in '가나다 라마바사']
        self.assertEqual(layout.breaks(chars, 5000), [0, 4])

    def test_char_mode(self):
        old = layout.BREAK_MODE
        layout.BREAK_MODE = 'char'
        try:
            chars = [(c, 1000) for c in '가나다 라마바사']
            self.assertEqual(layout.breaks(chars, 5000), [0, 5])   # splits 라|마
            chars = [(c, 1000) for c in '가나다라마바사']
            self.assertEqual(layout.breaks(chars, 5000), [0, 5])
        finally:
            layout.BREAK_MODE = old

    def test_number_stays_whole(self):
        chars = [(c, 551) for c in '16,000,000']
        self.assertEqual(layout.breaks(chars, 6000), [0])


class TestReflow(unittest.TestCase):
    def setUp(self):
        self.book = layout.FontBook(_header())

    def _para(self, text, cp='0', pp='0'):
        return (f'<hp:p id="0" paraPrIDRef="{pp}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                f'<hp:run charPrIDRef="{cp}"><hp:t>{text}</hp:t></hp:run><hp:linesegarray>'
                '<hp:lineseg textpos="0" vertpos="0" vertsize="1000" textheight="1000" baseline="850" '
                'spacing="600" horzpos="0" horzsize="8000" flags="393216"/></hp:linesegarray></hp:p>')

    def test_continuation_flags_and_vertpos(self):
        p, vend, n = layout.reflow_paragraph(self._para('가' * 40), self.book, width=8000)
        self.assertGreater(n, 1)
        flags = re.findall(r'flags="(\d+)"', p)
        self.assertEqual(flags[0], '393216')
        self.assertTrue(all(f == '1441792' for f in flags[1:]))
        vps = [int(v) for v in re.findall(r'vertpos="(\d+)"', p)]
        self.assertEqual(vps, sorted(vps))
        self.assertEqual(len(set(vps)), len(vps))

    def test_ratio_narrows_glyphs(self):
        book = layout.FontBook(_header())
        cp = next(iter(book.char))
        w100 = book.glyph('가', cp)
        book.char[cp]['ratio'] = 50
        self.assertAlmostEqual(book.glyph('가', cp), w100 / 2, delta=1)


class TestAudit(unittest.TestCase):
    def test_template_has_no_r20(self):
        issues = audit_hwpx.audit(TEMPLATE)
        self.assertFalse([i for i in issues if i['rule'] == 'R20'])

    def test_grey_guide_style_is_an_error(self):
        tmp = tempfile.mkdtemp()
        try:
            out = os.path.join(tmp, 'grey.hwpx')
            zi = zipfile.ZipFile(TEMPLATE)
            with zipfile.ZipFile(out, 'w') as zo:
                for info in zi.infolist():
                    data = zi.read(info.filename)
                    if info.filename == 'Contents/header.xml':
                        data = re.sub(rb'textColor="#000000"', b'textColor="#808080"', data)
                    zo.writestr(info, data, compress_type=info.compress_type)
            issues = audit_hwpx.audit(out)
            self.assertTrue([i for i in issues if i['rule'] == 'R20' and i['level'] == 'ERROR'])
        finally:
            shutil.rmtree(tmp)

    def test_cli_exit_status(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'audit_hwpx.py'), TEMPLATE],
                           capture_output=True, text=True)
        self.assertIn(r.returncode, (0, 1))
        self.assertIn('errors', r.stdout)


if __name__ == '__main__':
    unittest.main()
