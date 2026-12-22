#!/usr/bin/env python3
"""
Audit a filled or generated HWPX for the layout defects that Hancom shows on
open but XML validation never catches.  Read-only.

    python3 scripts/audit_hwpx.py FILE.hwpx [--json] [--all]

Checks (rule numbers refer to SKILL.md):
  R15  multi-line paragraph without continuation flags (1441792)  → hanging indent drawn wrong
  R18  stored line breaks differ from Hancom's layout (layout.py)  → ragged/justify gaps, odd wraps
  R14  table <hp:sz height> != sum of row heights (one-page tables)   → overlap / gaps after the table
  R10  rowCnt / rowAddr out of sequence
  R20  filled text still in the form's guide style (grey / italic charPr)
  R21  placeholder left in the form ( …  【】  OO  ○○  예시  작성 )
  R22  a number or single word wider than its cell                → wraps mid-number
  R23  stored line data taller than its row                         → Hancom grows the row, sz goes stale
  R24  a word cut at a line end, or a 1–2 character last line        → fix with 자간 (layout.fit_spacing)

Exit status 1 when any ERROR is found.
"""
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout  # noqa: E402

GUIDE_COLORS = {'#808080', '#7F7F7F', '#A6A6A6', '#999999', '#969696', '#0000FF'}
PLACEHOLDER = re.compile(r'^…$|【[^】]*】|○○|OO|ㅇㅇ|\(예시\)|예시\)|작성\s*예시|XXX')


def _text(p):
    return ''.join(t for _, t in layout._runs(p))


def _iter_tables(x):
    for m in re.finditer(r'<hp:tbl ', x):
        s, d = m.start(), 0
        for n in re.finditer(r'<hp:tbl |</hp:tbl>', x[s:]):
            d += 1 if n.group(0) == '<hp:tbl ' else -1
            if d == 0:
                yield s, s + n.end()
                break


def _strip_nested(tb):
    inner = tb[tb.find('>') + 1:]
    while True:
        a = inner.find('<hp:tbl ')
        if a < 0:
            return inner
        d = 0
        for n in re.finditer(r'<hp:tbl |</hp:tbl>', inner[a:]):
            d += 1 if n.group(0) == '<hp:tbl ' else -1
            if d == 0:
                inner = inner[:a] + inner[a + n.end():]
                break


def audit(path):
    z = zipfile.ZipFile(path)
    header = z.read('Contents/header.xml').decode('utf-8')
    book = layout.FontBook(header)
    issues = []

    def add(level, rule, where, msg):
        issues.append(dict(level=level, rule=rule, where=where, msg=msg))

    for name in sorted(n for n in z.namelist() if re.match(r'Contents/section\d+\.xml', n)):
        x = z.read(name).decode('utf-8')
        pg = re.search(r'<hp:pagePr [^>]*height="(\d+)".*?<hp:margin header="(\d+)" footer="(\d+)" '
                       r'gutter="\d+" left="\d+" right="\d+" top="(\d+)" bottom="(\d+)"', x, re.S)
        body_h = int(pg.group(1)) - sum(int(pg.group(i)) for i in (2, 3, 4, 5)) if pg else 70000
        # ---- paragraphs
        for m in re.finditer(r'<hp:p [^>]*>.*?</hp:p>', x, re.S):
            p = m.group(0)
            if '<hp:p ' in p[5:]:
                continue                        # outer host paragraph; inner ones are visited too
            txt = _text(p)
            where = f'{name}: "{txt[:24]}"'
            segs = re.findall(r'<hp:lineseg ([^>]*)/>', p)
            if len(segs) > 1 and not any('flags="1441792"' in s for s in segs[1:]):
                pp = re.search(r'paraPrIDRef="(\d+)"', p).group(1)
                hanging = book.para.get(pp, {}).get('intent', 0) != 0
                add('ERROR' if hanging else 'WARN', 'R15', where,
                    f'{len(segs)} lines, none flagged as continuation (1441792)'
                    + (' — indent will be drawn wrong' if hanging else ''))
            if txt.strip() and segs:
                new, _, n = layout.reflow_paragraph(p, book)
                old_tp = [int(v) for v in re.findall(r'textpos="(\d+)"', p[p.rfind('<hp:linesegarray>'):])]
                new_tp = [int(v) for v in re.findall(r'textpos="(\d+)"', new[new.rfind('<hp:linesegarray>'):])]
                if n and old_tp != new_tp:
                    add('WARN', 'R18', where, f'stored breaks {old_tp} vs layout {new_tp}')
            tps = [int(v) for v in re.findall(r'textpos="(\d+)"', p[p.rfind('<hp:linesegarray>'):])] if segs else []
            if len(tps) > 1 and txt.strip():
                cut = [e for e in tps[1:] if 0 < e < len(txt) and txt[e - 1] != ' '
                       and len(re.findall(r'\S+', txt[txt.rfind(' ', 0, e) + 1:])[0]) <= 12]
                if cut:
                    e = cut[0]
                    add('WARN', 'R24', where, f'word cut at line end: "{txt[max(0, e - 6):e]}|{txt[e:e + 6]}" — adjust 자간 (layout.fit_spacing)')
                elif len(txt[tps[-1]:].strip()) < 3 and ' ' in txt.strip():
                    add('WARN', 'R24', where, f'orphan last line "{txt[tps[-1]:].strip()}"')
            for cp, t in layout._runs(p):
                c = book.char.get(cp)
                if t.strip() and c and (c['color'].upper() in GUIDE_COLORS or c['italic']):
                    add('ERROR', 'R20', where, f'text in guide style charPr {cp} ({c["color"]}{", italic" if c["italic"] else ""})')
                    break
            if PLACEHOLDER.search(txt.strip()):
                add('WARN', 'R21', where, 'placeholder text left in the form')
        # ---- tables
        for ti, (s, e) in enumerate(_iter_tables(x)):
            tb = x[s:e]
            head = tb[:tb.find('>') + 1]
            inner = _strip_nested(tb)
            rows = re.findall(r'<hp:tr>.*?</hp:tr>', inner, re.S)
            rc = int(re.search(r'rowCnt="(\d+)"', head).group(1))
            where = f'{name}: table {ti}'
            if rc != len(rows):
                add('ERROR', 'R10', where, f'rowCnt {rc} but {len(rows)} rows')
            for ri, r in enumerate(rows):
                addrs = set(int(v) for v in re.findall(r'rowAddr="(\d+)"', r))
                if ri not in addrs:
                    add('ERROR', 'R10', where, f'row {ri} has rowAddr {sorted(addrs)}')
            sz = re.search(r'<hp:sz width="\d+" widthRelTo="\w+" height="(\d+)"', tb)
            heights = []
            for r in rows:
                hs = re.findall(r'rowSpan="1"/><hp:cellSz width="\d+" height="(\d+)"', r)
                heights.append(max(int(h) for h in hs) if hs else 0)
            if sz and heights and int(sz.group(1)) != sum(heights):
                if sum(heights) > body_h:
                    add('INFO', 'R14', where, f'spans pages: sz {sz.group(1)} (Hancom keeps the first-page part), rows {sum(heights)}')
                else:
                    add('WARN', 'R14', where, f'sz height {sz.group(1)} != row sum {sum(heights)} — after editing rows set sz = row sum')
            # cells: content height and long tokens
            for c in re.findall(r'<hp:tc .*?</hp:tc>', inner, re.S):
                a = c.find('<hp:subList')
                if a < 0:
                    continue
                a = c.find('>', a) + 1
                b = c.rfind('</hp:subList>')
                sub = c[a:b]
                ch = re.search(r'<hp:cellSz width="(\d+)" height="(\d+)"', c[b:])
                mg = re.search(r'<hp:cellMargin left="(\d+)" right="(\d+)" top="(\d+)" bottom="(\d+)"', c[b:])
                span = re.search(r'rowSpan="(\d+)"', c[b:])
                if not (ch and mg):
                    continue
                inner_w, _ = layout.cell_box(c, head + tb[len(head):tb.find('<hp:tr>')])
                for pa, pb in layout.top_paragraphs(sub):
                    p = sub[pa:pb]
                    for cp, t in layout._runs(p):
                        for tok in re.findall(r'[0-9A-Za-z][0-9A-Za-z,.\-%/×]*', t):
                            w = layout.text_width(tok, book, cp)
                            if w > int(ch.group(1)):
                                add('ERROR', 'R22', where, f'"{tok}" is {int(w)} wide, cell width {ch.group(1)} — it will wrap mid-token')
                            elif w > inner_w:
                                add('WARN', 'R22', where, f'"{tok}" is {int(w)} wide, cell inner width {inner_w} — runs into the cell margin')
                if span and span.group(1) == '1':
                    # stored line data must fit the row (Hancom draws from it)
                    need = 0
                    for pa, pb in layout.top_paragraphs(sub):
                        for vp, vs in re.findall(r'vertpos="(\d+)" vertsize="(\d+)"', sub[pa:pb][sub[pa:pb].rfind('<hp:linesegarray>'):]):
                            need = max(need, int(vp) + int(vs))
                    need += int(mg.group(3)) + int(mg.group(4))
                    if need > int(ch.group(2)) + 50:
                        t = _text(sub)[:20]
                        add('WARN', 'R23', where, f'cell "{t}" stored lines reach {need}, row height {ch.group(2)}')
    return issues


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    issues = audit(sys.argv[1])
    if '--json' in sys.argv:
        print(json.dumps(issues, ensure_ascii=False, indent=1))
    else:
        for i in issues:
            if i['level'] == 'INFO' and '--all' not in sys.argv:
                continue
            print(f"{i['level']:5} {i['rule']:4} {i['where']}  {i['msg']}")
        e = sum(i['level'] == 'ERROR' for i in issues)
        w = sum(i['level'] == 'WARN' for i in issues)
        print(f'\n{e} errors, {w} warnings')
    sys.exit(1 if any(i['level'] == 'ERROR' for i in issues) else 0)


if __name__ == '__main__':
    main()
