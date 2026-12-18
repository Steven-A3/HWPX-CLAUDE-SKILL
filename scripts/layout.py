#!/usr/bin/env python3
"""
Line layout for HWPX paragraphs — Rules 15, 18, 19 as code.

Hancom draws a freshly opened file from the stored <hp:linesegarray>; it does
not recompute line breaks, and saving the file in Hancom does not rewrite the
line data of paragraphs nobody edited.  So every paragraph whose text or width
we touch must be given Hancom's own line breaks, flags and vertpos.

Public API
    FontBook(header_xml)                      — fonts/sizes of every charPr, intent of every paraPr
    reflow_paragraph(p_xml, book, width=None, vstart=0) -> (new_p_xml, vend, n_lines)
    reflow_sublist(sub_xml, book, width=None) -> (new_sub_xml, content_height)
    breaks(chars, width, hang=0)              — line start indexes for [(ch, width_hwpunit), ...]
    text_width(text, book, char_pr_id)        — width in HWPUNIT

Width tables are em multiples taken from fonts Hancom embedded in its own PDF
export (pdfplumber, min(width/size) per glyph).  Space is laid out at 0.5 em
whatever the glyph says.  Unknown fonts fall back to the 맑은 고딕 table.
"""
import re

# ---- glyph widths (em) ------------------------------------------------------
MALGUN = {
    ' ': 0.5, ',': 0.219, '.': 0.219, ':': 0.219, '·': 0.219, ';': 0.219,
    '‘': 0.231, '’': 0.231, '(': 0.305, ')': 0.305, '-': 0.41, '*': 0.425,
    '+': 0.701, '=': 0.701, '>': 0.701, '<': 0.701, '~': 0.701, '×': 0.701,
    '※': 0.8, '&': 0.818, '%': 0.836, '→': 0.95, '—': 1.026, '/': 0.43,
    'I': 0.27, 'L': 0.48, 'F': 0.499, 'E': 0.517, 'T': 0.534, 'S': 0.543,
    'P': 0.571, 'B': 0.583, 'K': 0.59, 'R': 0.61, 'C': 0.635, 'A': 0.658,
    'U': 0.703, 'D': 0.717, 'N': 0.765, 'O': 0.773, 'Q': 0.773, 'M': 0.917,
    'W': 0.954, 'G': 0.70, 'H': 0.74, 'J': 0.40, 'V': 0.63, 'X': 0.60,
    'Y': 0.58, 'Z': 0.58,
    'i': 0.246, 'l': 0.246, 'f': 0.316, 't': 0.345, 'r': 0.354, 's': 0.433,
    'z': 0.462, 'x': 0.465, 'c': 0.473, 'v': 0.487, 'y': 0.493, 'a': 0.52,
    'e': 0.535, 'n': 0.578, 'u': 0.578, 'h': 0.579, 'o': 0.599, 'b': 0.601,
    'p': 0.601, 'd': 0.602, 'g': 0.60, 'k': 0.52, 'j': 0.25, 'q': 0.60,
    'w': 0.736, 'm': 0.88,
}
for _d in '0123456789':
    MALGUN[_d] = 0.551

# 휴먼명조 (hangul 1.0, space 0.5 — measured).  Its Latin side is usually a
# different face (HCI Poppy); Hancom on macOS substitutes a Palatino-like serif.
SERIF_LATIN = {' ': 0.5, ',': 0.25, '.': 0.25, ':': 0.25, ';': 0.25, '·': 0.25,
               '(': 0.333, ')': 0.333, '-': 0.333, '~': 0.606, '%': 0.889,
               '/': 0.606, '→': 0.97, '◦': 0.97, '×': 0.606}
for _d in '0123456789':
    SERIF_LATIN[_d] = 0.5
for _c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
    SERIF_LATIN[_c] = 0.68
for _c in 'abcdefghijklmnopqrstuvwxyz':
    SERIF_LATIN[_c] = 0.5
SERIF_LATIN.update({'i': 0.28, 'l': 0.28, 'f': 0.33, 't': 0.33, 'j': 0.27,
                    'm': 0.82, 'w': 0.76, 'I': 0.34, 'M': 0.83, 'W': 0.95})

FACE_TABLES = {          # face name → table (hangul side is 1.0 for every face)
    '맑은 고딕': MALGUN,
    '휴먼명조': SERIF_LATIN, 'HCI Poppy': SERIF_LATIN, '함초롬바탕': SERIF_LATIN,
}

CLOSERS = ",.)]}·~%:;!?」』’”"
OPENERS = "([{「『‘“"


def is_wide(ch):
    o = ord(ch)
    return (0x1100 <= o <= 0x11FF or 0x2E80 <= o <= 0xA4CF or
            0xAC00 <= o <= 0xD7A3 or 0xF900 <= o <= 0xFAFF or
            0xFE30 <= o <= 0xFE4F or 0xFF00 <= o <= 0xFF60 or
            0x2460 <= o <= 0x24FF or 0x25A0 <= o <= 0x25FF or
            0x3000 <= o <= 0x303F or o >= 0xF0000)


def can_break(t, i):
    """May a line start at t[i]?  (Rule 18: Hancom breaks per character.)"""
    c, p = t[i], t[i - 1]
    if c == ' ' or c in CLOSERS:
        return False
    if p == ' ':
        return True
    if p in OPENERS:
        return False
    if is_wide(c) or is_wide(p):
        return True
    return c in OPENERS + '→' or p in '·→'


def breaks(chars, width, hang=0):
    """chars: [(ch, w_hwpunit)].  Line start indexes; lines after the first are
    `hang` narrower (hanging indent)."""
    return _breaks_with_indent(chars, width, 0, hang)


class FontBook:
    """Reads header.xml once: charPr → (height, hangul face, latin face, spacing%),
    paraPr → (intent, left, lineSpacing%)."""

    def __init__(self, header_xml):
        faces = {}
        for lang in ('HANGUL', 'LATIN'):
            m = re.search(r'<hh:fontface lang="%s".*?</hh:fontface>' % lang, header_xml, re.S)
            faces[lang] = dict(re.findall(r'<hh:font id="(\d+)" face="([^"]+)"', m.group(0))) if m else {}
        self.char = {}
        for m in re.finditer(r'<hh:charPr id="(\d+)" height="(\d+)"[^>]*textColor="([^"]+)".*?</hh:charPr>',
                             header_xml, re.S):
            b = m.group(0)
            fr = re.search(r'<hh:fontRef hangul="(\d+)" latin="(\d+)"', b)
            sp = re.search(r'<hh:spacing hangul="(-?\d+)" latin="(-?\d+)"', b)
            ra = re.search(r'<hh:ratio hangul="(\d+)" latin="(\d+)"', b)
            self.char[m.group(1)] = dict(
                height=int(m.group(2)), color=m.group(3),
                hangul=faces['HANGUL'].get(fr.group(1), '') if fr else '',
                latin=faces['LATIN'].get(fr.group(2), '') if fr else '',
                spacing=int(sp.group(1)) if sp else 0,
                spacing_latin=int(sp.group(2)) if sp else 0,
                ratio=int(ra.group(1)) if ra else 100,
                ratio_latin=int(ra.group(2)) if ra else 100,
                italic='<hh:italic' in b, bold='<hh:bold' in b)
        self.para = {}
        for m in re.finditer(r'<hh:paraPr id="(\d+)".*?</hh:paraPr>', header_xml, re.S):
            b = m.group(0)
            case = b.split('<hp:default>')[0]
            it = re.search(r'<hc:intent value="(-?\d+)"', case)
            lf = re.search(r'<hc:left value="(-?\d+)"', case)
            ls = re.search(r'<hh:lineSpacing type="(\w+)" value="(\d+)"', case)
            al = re.search(r'<hh:align horizontal="(\w+)"', b)
            self.para[m.group(1)] = dict(
                intent=int(it.group(1)) if it else 0, left=int(lf.group(1)) if lf else 0,
                ls_type=ls.group(1) if ls else 'PERCENT', ls=int(ls.group(2)) if ls else 160,
                align=al.group(1) if al else 'JUSTIFY')

    def glyph(self, ch, cp):
        c = self.char.get(cp) or {'height': 1000, 'latin': ''}
        em = c['height']
        wide = is_wide(ch)
        ratio = c.get('ratio', 100) if wide or ch == ' ' else c.get('ratio_latin', 100)
        spacing = c.get('spacing', 0) if wide or ch == ' ' else c.get('spacing_latin', 0)
        if ch == ' ':
            r = 0.5
        elif wide:
            r = 1.0
        else:
            r = FACE_TABLES.get(c['latin'], MALGUN).get(ch, 0.6)
        # 장평(ratio) narrows the glyph; 자간(spacing) adds a share of the em
        return em * (r * ratio / 100.0 + spacing / 100.0)


def _runs(p_xml):
    """[(charPrIDRef, text)] of a paragraph, ignoring nested objects."""
    out = []
    for m in re.finditer(r'<hp:run charPrIDRef="(\d+)"(/>|>(.*?)</hp:run>)', p_xml, re.S):
        body = m.group(3) or ''
        body = re.sub(r'<hp:(tbl|pic|container|ctrl|secPr).*?</hp:\1>', '', body, flags=re.S)
        txt = ''.join(re.findall(r'<hp:t>([^<]*)</hp:t>', body))
        txt = txt.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')
        out.append((m.group(1), txt))
    return out


def text_width(text, book, cp):
    return sum(book.glyph(ch, cp) for ch in text)


def reflow_paragraph(p_xml, book, width=None, vstart=0):
    """Rewrite one paragraph's linesegarray.  Returns (xml, vend, n_lines).
    Skips (returns unchanged) paragraphs that host tables/pictures."""
    k = p_xml.rfind('<hp:linesegarray>')
    if k < 0 or re.search(r'<hp:(tbl|pic|container) ', p_xml):
        return p_xml, vstart, 0
    pp = re.search(r'paraPrIDRef="(\d+)"', p_xml).group(1)
    para = book.para.get(pp, {'intent': 0, 'left': 0, 'ls_type': 'PERCENT', 'ls': 160})
    old = re.search(r'<hp:lineseg [^>]*/>', p_xml[k:])
    g = (lambda a: int(re.search(a + r'="(-?\d+)"', old.group(0)).group(1))) if old else None
    horz = width if width is not None else (g('horzsize') if g else 40000)
    chars = []
    for cp, txt in _runs(p_xml):
        chars += [(ch, book.glyph(ch, cp)) for ch in txt]
    cps = [cp for cp, _ in _runs(p_xml)] or ['0']
    h = max(book.char.get(cp, {'height': 1000})['height'] for cp in cps)
    if para['ls_type'] == 'PERCENT':
        spacing = int(round(h * (para['ls'] - 100) / 100.0))
    else:
        spacing = g('spacing') if g else int(h * 0.6)
    base = int(round(h * 0.85))
    intent = para['intent']
    hang = -intent if intent < 0 else 0
    first_cut = intent if intent > 0 else 0
    avail = horz - para['left']
    if chars:
        # first line loses a positive indent; later lines lose a hanging indent
        starts = _breaks_with_indent(chars, avail, first_cut, hang)
    else:
        starts = [0]
    segs, v = [], vstart
    for i, s in enumerate(starts):
        fl = 393216 if i == 0 else 1441792
        segs.append(f'<hp:lineseg textpos="{s}" vertpos="{v}" vertsize="{h}" textheight="{h}" '
                    f'baseline="{base}" spacing="{spacing}" horzpos="0" horzsize="{horz}" flags="{fl}"/>')
        v += h + spacing
    e = p_xml.find('</hp:linesegarray>', k) + len('</hp:linesegarray>')
    return p_xml[:k] + '<hp:linesegarray>' + ''.join(segs) + '</hp:linesegarray>' + p_xml[e:], v, len(starts)


BREAK_MODE = 'word'   # 'word': last space that fits, else per character; 'char': per character


def _breaks_with_indent(chars, avail, first_cut, hang, mode=None):
    """Line starts.  First line is `first_cut` narrower (positive indent), later
    lines `hang` narrower (hanging indent).

    mode 'word' (default) ends a line at the last space that fits and splits a
    word only when no space fits; this matched Hancom's own breaks in 66% of the
    multi-line paragraphs of assets/template.hwpx (char-only: 41%).  mode 'char'
    is the rule SKILL.md Rule 18 measured on a 맑은 고딕 justified report.
    Measure on the document at hand (Rule 18 'Verify') before trusting either."""
    mode = mode or BREAK_MODE
    t = ''.join(c for c, _ in chars)
    w = [x for _, x in chars]

    def span(a, b):
        while b > a and t[b - 1] == ' ':
            b -= 1
        return sum(w[a:b])

    out, a = [0], 0
    while True:
        lim = avail - (first_cut if len(out) == 1 else hang)
        if span(a, len(t)) <= lim:
            return out
        okc = [e for e in range(a + 1, len(t)) if can_break(t, e) and span(a, e) <= lim]
        okw = [e for e in okc if t[e - 1] == ' '] if mode == 'word' else []
        ok = okw or okc
        e = ok[-1] if ok else a + 1
        while e < len(t) and t[e] == ' ':
            e += 1
        if e >= len(t):
            return out
        out.append(e)
        a = e


def top_paragraphs(sub):
    """(start, end) of the direct child <hp:p> of a subList body string."""
    res, i, depth, start = [], 0, 0, None
    for m in re.finditer(r'<hp:p [^>]*>|</hp:p>', sub):
        if m.group(0).startswith('<hp:p '):
            if depth == 0:
                start = m.start()
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                res.append((start, m.end()))
    return res


def reflow_sublist(sub, book, width=None):
    """Reflow every direct paragraph of a cell body (text between <hp:subList ...> and
    </hp:subList>).  Returns (new_sub, content_height)."""
    out, last, v, last_sp = [], 0, 0, 0
    for a, b in top_paragraphs(sub):
        p = sub[a:b]
        np, v2, n = reflow_paragraph(p, book, width, v)
        if n == 0:   # host paragraph: keep, advance by its stored height
            segs = re.findall(r'vertsize="(\d+)"[^>]*spacing="(-?\d+)"', p[p.rfind('<hp:linesegarray>'):])
            v2 = v + sum(int(x) + int(y) for x, y in segs)
        out.append(sub[last:a])
        out.append(np)
        last = b
        last_sp = int(re.findall(r'spacing="(-?\d+)"', np[np.rfind('<hp:linesegarray>'):] or 'spacing="0"')[-1]) \
            if '<hp:lineseg ' in np[np.rfind('<hp:linesegarray>'):] else 0
        v = v2
    out.append(sub[last:])
    return ''.join(out), v - last_sp
