import sys, json, base64, os, time, re, datetime

# ===== KB_FIX_V1 (2026-10-21): dijakritika u svim dokumentima =====
# SQL char/varchar (cp1250) se kroz FreeTDS dekodira kao cp1252 -> "Ureðaj"/"Hadžiæi".
# Popravljamo artefakte na ulazu (idempotentno), pa Word/Excel uvijek imaju đ/ž/č/ć/š.
_KB_MAP = {
    '\u00f0': '\u0111', '\u00d0': '\u0110',
    '\u00e6': '\u0107', '\u00c6': '\u0106',
    '\u00e8': '\u010d', '\u00c8': '\u010c',
    '\u00f8': '\u0159', '\u00d8': '\u0158',
}
_KB_REP = str.maketrans(_KB_MAP)
_KB_CHARS = tuple(_KB_MAP.keys())


def _kb(s):
    try:
        if s is None:
            return s
        t = s if isinstance(s, str) else str(s)
        return t.translate(_KB_REP) if any(c in t for c in _KB_CHARS) else t
    except Exception:
        return s


def _kb_deep(o, depth=0):
    if depth > 6:
        return o
    try:
        if isinstance(o, str):
            return _kb(o)
        if isinstance(o, list):
            return [_kb_deep(x, depth + 1) for x in o]
        if isinstance(o, tuple):
            return tuple(_kb_deep(x, depth + 1) for x in o)
        if isinstance(o, dict):
            return {k: _kb_deep(v, depth + 1) for k, v in o.items()}
        return o
    except Exception:
        return o


_XLSX_NUM_RE = re.compile(r'^-?(0|[1-9]\d*)([.,]\d+)?$')


def _xlsx_num(v):
    """XLSX_NUM_V1: '200'/'52.70'/'52,70' -> int/float; ostalo ostaje kako jeste."""
    try:
        if isinstance(v, bool):
            return v
        if isinstance(v, (int, float)):
            return v
        if isinstance(v, str):
            s = v.strip()
            # NE diraj stringove sa vodecom nulom ("061...", "00123") niti >15 cifara
            # (Excel gubi preciznost); ostaju tekst.
            if _XLSX_NUM_RE.match(s) and sum(ch.isdigit() for ch in s) <= 15:
                t = s.replace(',', '.')
                return float(t) if '.' in t else int(t)
            return v
        return v
    except Exception:
        return v


try:
    spec = json.loads(base64.b64decode(sys.argv[1]).decode('utf-8'))
except Exception as e:
    print(json.dumps({'ok': False, 'err': 'spec ' + str(e)})); sys.exit(1)
spec = _kb_deep(spec)
kind = spec.get('kind')
# DOC_TABLE_V1: model cesto posalje tabelu kao spec['table']={cols,rows} -> normalizuj u cols/rows
_tbl = spec.get('table') if isinstance(spec.get('table'), dict) else None
if _tbl:
    if not spec.get('cols'):
        spec['cols'] = _tbl.get('cols')
    if not spec.get('rows'):
        spec['rows'] = _tbl.get('rows')
outdir = os.environ.get('GAMA_DOC_OUT', '/opt/gama-harness/out')
os.makedirs(outdir, exist_ok=True)
out = os.path.join(outdir, 'gama_%d.%s' % (int(time.time() * 1000), 'xlsx' if kind == 'xlsx' else 'docx'))
try:
    if kind == 'xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook(); ws = wb.active
        ws.title = (spec.get('title') or 'Lista')[:31]
        cols = spec.get('cols') or []
        if cols:
            ws.append([str(c) for c in cols])
            for i in range(1, len(cols) + 1):
                ws.cell(row=1, column=i).font = Font(bold=True)
        ws.freeze_panes = 'A2'
        _x_rows = 0
        for r in (spec.get('rows') or []):
            ws.append([('' if v is None else _xlsx_num(v)) for v in r])
            _x_rows += 1
        _x_cols = len(cols)
        for i, c in enumerate(cols, 1):
            if i <= 26:
                ws.column_dimensions[chr(64 + i)].width = 22
        wb.save(out)
    elif kind == 'docx':
        import docx
        from docx.shared import Pt, Mm, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.oxml.ns import qn
        from docx.oxml import OxmlElement

        def _rgb(c):
            c = (c or '1F4E79').lstrip('#')
            try:
                return RGBColor(int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
            except Exception:
                return RGBColor(0x1F, 0x4E, 0x79)

        ACC = spec.get('accent') or '1F4E79'
        BRAND = spec.get('brand') or 'GAMA TRADE'
        DOC = docx.Document()

        # --- A4 stranica ---
        sec = DOC.sections[0]
        sec.page_width = Mm(210); sec.page_height = Mm(297)
        sec.left_margin = sec.right_margin = Mm(20)
        sec.top_margin = Mm(16); sec.bottom_margin = Mm(16)
        sec.different_first_page_header_footer = True

        def _shade(cell, hexcolor):
            tcPr = cell._tc.get_or_add_tcPr()
            shd = OxmlElement('w:shd'); shd.set(qn('w:val'), 'clear')
            shd.set(qn('w:color'), 'auto'); shd.set(qn('w:fill'), hexcolor)
            tcPr.append(shd)

        def _field(par, code):
            r = par.add_run()
            f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
            it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = code
            f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'end')
            r._r.append(f1); r._r.append(it); r._r.append(f2)

        def _table(cols, rows):
            if not cols:
                return None
            t = DOC.add_table(rows=1, cols=len(cols))
            try:
                t.style = 'Light Grid Accent 1'
            except Exception:
                t.style = 'Table Grid'
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            hdr = t.rows[0].cells
            for i, c in enumerate(cols):
                hdr[i].text = ''
                run = hdr[i].paragraphs[0].add_run(str(c))
                run.bold = True; run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                _shade(hdr[i], ACC)
            for r in rows:
                cells = t.add_row().cells
                for i, v in enumerate(r):
                    if i < len(cells):
                        cells[i].text = '' if v is None else str(v)
            DOC.add_paragraph('')
            return t

        t = spec.get('title') or 'Dokument'
        subtitle = spec.get('subtitle') or ''
        author = spec.get('author') or BRAND
        date_s = spec.get('date') or datetime.date.today().strftime('%d.%m.%Y')
        cover = spec.get('cover', True)

        # --- naslovna strana ---
        if cover:
            for _ in range(4):
                DOC.add_paragraph('')
            p = DOC.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(str(t)); r.bold = True; r.font.size = Pt(30); r.font.color.rgb = _rgb(ACC)
            if subtitle:
                p2 = DOC.add_paragraph(); p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r2 = p2.add_run(str(subtitle)); r2.italic = True; r2.font.size = Pt(14)
            DOC.add_paragraph('')
            pl = DOC.add_paragraph(); pl.alignment = WD_ALIGN_PARAGRAPH.CENTER
            rl = pl.add_run('_' * 40); rl.font.color.rgb = _rgb(ACC)
            for _ in range(2):
                DOC.add_paragraph('')
            for lbl in (author, date_s):
                pp = DOC.add_paragraph(); pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                rr = pp.add_run(str(lbl)); rr.font.size = Pt(12)
            DOC.add_page_break()

        # --- header/footer (od 2. strane) ---
        hp = sec.header.paragraphs[0]; hp.text = ''
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = hp.add_run('%s  |  %s' % (BRAND, t)); hr.font.size = Pt(8); hr.font.color.rgb = _rgb(ACC)
        fp = sec.footer.paragraphs[0]; fp.text = ''
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pre = fp.add_run('%s   -   Stranica ' % BRAND); pre.font.size = Pt(8)
        _field(fp, 'PAGE')
        fp.add_run(' / ').font.size = Pt(8)
        _field(fp, 'NUMPAGES')

        # --- tijelo: naslovi, paragrafi, tabele (pipe) ---
        paras = list(spec.get('paras') or [])
        pending = []

        def _flush():
            if pending:
                _table(pending[0], pending[1:])
                del pending[:]

        for raw in paras:
            line = '' if raw is None else str(raw)
            cells = None
            is_sep = False
            # DOC_PIPE_STRICT_V1 (V6): tabela SAMO ako red POCINJE sa '|' (sprijeci da
            # paragraf "Tabela 3x3: A | B | C" postane zalutala tabela).
            if '|' in line and line.strip().startswith('|'):
                sc = line.strip()
                if sc.startswith('|'):
                    sc = sc[1:]
                if sc.endswith('|'):
                    sc = sc[:-1]
                cand = [c.strip() for c in sc.split('|')]
                if cand and all(re.fullmatch(r':?-{2,}:?', c) for c in cand if c != ''):
                    is_sep = True
                elif cand:
                    cells = cand
            if is_sep:
                continue
            if cells:
                if pending and len(cells) != len(pending[0]):
                    _flush()
                pending.append(cells)
                continue
            _flush()
            st = line.strip()
            if not st:
                continue
            if st.startswith('### '):
                DOC.add_heading(st[4:], level=3)
            elif st.startswith('## '):
                DOC.add_heading(st[3:], level=2)
            elif st.startswith('# '):
                DOC.add_heading(st[2:], level=1)
            elif st.startswith('- ') or st.startswith('* '):
                DOC.add_paragraph(st[2:], style='List Bullet')
            else:
                DOC.add_paragraph(st)
        _flush()

        # --- cols/rows kao docx tabela ---
        if spec.get('cols'):
            _table(list(spec.get('cols') or []), list(spec.get('rows') or []))

        DOC.save(out)
        _tbl_n = len(DOC.tables)
    else:
        print(json.dumps({'ok': False, 'err': 'unknown kind'})); sys.exit(1)
    _res = {'ok': True, 'path': out, 'bytes': os.path.getsize(out)}
    if kind == 'docx':
        _res['tables'] = int(_tbl_n)
    if kind == 'xlsx':
        _res['rows'] = int(_x_rows)
        _res['cols'] = int(_x_cols)
    print(json.dumps(_res))
except Exception as e:
    print(json.dumps({'ok': False, 'err': str(e)}))
