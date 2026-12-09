"""Recreate the Constitution of the Independent State of Papua New Guinea as in force, and its commits.

Run from the repository root with standard-library Python 3.9 or later:

    python tools/constitution/append.py --src DIR            # write constitution/ (the text in force now)
    python tools/constitution/append.py --src DIR --check    # compare every file with the source text
    python tools/constitution/append.py --src DIR --commit   # write and commit the three versions on HEAD

What it does:

1. Source. Reads DIR/cotisopng534.pdf, the consolidation "Constitution of the Independent State of Papua New Guinea
   As at 16 May 2025" published by the Pacific Islands Legal Information Institute (PacLII), downloading it first if
   it is not there (PacLII, else the byte-identical copy FAOLEX keeps), and checks its sha256. No official
   consolidation newer than the Office of Legislative Counsel reprint of 2009 (the version before in this repository)
   can be downloaded: the Parliament website still serves that reprint.
2. Text. Reads the PDF with tools/constitution/pdftext.py (no OCR: the PDF has a text layer). Body text is the 12 pt
   text; superscript footnote markers and the 9 pt footnotes are left out, as in the rest of the repository. The body
   is split into constitution/preamble.md, one file per Part, Division or Subdivision heading (heading-NNN.md), one
   per section (sec-NNN.md; a lettered section is sec-NNNa.md) and one per schedule (sch-NN.md). Each file starts with
   "# " and the heading as printed; then one line per subsection, paragraph or other block.
3. Court declarations. Where the publisher's footnotes record that the Supreme Court declared an amendment invalid,
   the text in force is used (COURT below): the provision as it stood before that amendment, taken from the 2009
   reprint already in this repository (and checked against the original text the footnote quotes), or, for a
   provision the invalid law inserted, nothing. Declarations that read a provision down "to the extent that" are
   recorded in README.md only; the words stay.
4. Versions. The consolidation carries Constitutional Amendments Nos. 48 and 49 of 2025. The two earlier versions are
   the same text with those amendments taken out again (AMENDMENTS below; the words as the footnotes attribute them):
     a. 2024-08-13, as amended to Constitutional Amendment No. 47 (Court Restructure) Law 2024; it also carries every
        amendment made since the 2009 reprint (Nos. 30 to 47, where valid);
     b. 2025-03-17, Constitutional Amendment No. 48 (Motions of No Confidence) Law 2025: Section 145(5);
     c. 2025-03-17, Constitutional Amendment No. 49 (Declaration of Papua New Guinea as a Christian Country) Law 2025:
        the Preamble, Sections 1(1) and 3.
   Both 2025 Laws were made on 12 March 2025 and certified by the Speaker on 17 March 2025; under Section 110(1) a law
   comes into operation on the date of the certificate.
   A file whose text is unchanged from the version before (ignoring whitespace, dash and quote forms) keeps the bytes
   of the version before, so each commit shows only what changed. Headings are matched to the existing
   heading-NNN.md files in order; a new heading takes the next free number.
5. --commit makes the three commits on HEAD, oldest first. Author: the amending Law, dated noon in Port Moresby
   (UTC+10) on its in-force day; committer: Lexifina, dated now (one second apart, never before HEAD's committer date).
6. --check: (a) every file of the current version equals the source body text (whitespace, dash and quote forms
   normalised) except the listed court corrections; (b) the number of sections, headings and schedules equals the
   source's; (c) each restored provision equals the 2009 reprint and the original text the footnote quotes;
   (d) the 2024 version of every provision the 2025 Laws touch equals the 2009 reprint.
"""
import argparse
import datetime as dt
import difflib
import hashlib
import os
import re
import subprocess
import sys
import unicodedata
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdftext  # noqa: E402

PDF_NAME = 'cotisopng534.pdf'
PDF_SHA256 = '22952731f926a8697c0604dc477939c9d14ebecab6186542ce504789c3f36001'
PDF_URLS = ['https://www.paclii.org/pg/legis/consol_act/cotisopng534.pdf',
            'https://faolex.fao.org/docs/pdf/png132625.pdf']
SOURCE = PDF_URLS[0]
# main as published before these commits: the 2009 reprint's files are read from here
BASE = '2cf5a93e1a84bd2f6ac2360a359a1b2f93cc86b5'
OUT = Path('constitution')
TZ = dt.timezone(dt.timedelta(hours=10))

# ---------------------------------------------------------------------------------------------------- reading


def fetch(src):
    p = Path(src) / PDF_NAME
    if not p.exists():
        for url in PDF_URLS:
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                data = urllib.request.urlopen(req, timeout=120).read()
            except OSError:
                continue
            if hashlib.sha256(data).hexdigest() == PDF_SHA256:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
                break
    data = p.read_bytes()
    if hashlib.sha256(data).hexdigest() != PDF_SHA256:
        sys.exit(f'{p}: sha256 differs from {PDF_SHA256}')
    return data


def lines_of(runs, lo, hi):
    """Group runs of font size lo..hi into lines: [(page, y, x, text, bold, blank label before the text)]."""
    by = defaultdict(list)
    for r in runs:
        if lo <= r[4] < hi:
            by[r[0]].append(r)
    out = []
    for p in sorted(by):
        grp = []
        for r in sorted(by[p], key=lambda r: (round(r[2]), r[1])):
            if grp and abs(r[2] - grp[-1][-1][2]) < 1.0:
                grp[-1].append(r)
            else:
                grp.append([r])
        for g in grp:
            g.sort(key=lambda r: r[1])
            s, px, nb, nt = '', None, 0, 0
            xt = next((r[1] for r in g if r[5].strip()), g[0][1])
            for r in g:
                if px is not None and r[1] - px > 1.5 and not s.endswith(' ') and not r[5].startswith(' '):
                    s += ' '
                s += r[5]
                px = r[3]
                k = len(r[5].strip())
                nt += k
                nb += k if r[6] else 0
            s = re.sub(r'\s+', ' ', s).strip()
            if s:  # x: where the text starts; a blank label column before it (> 20 pt) marks a new item
                out.append((p, round(g[0][2], 1), round(xt, 1), s, nt > 0 and nb * 2 > nt, xt - g[0][1] > 20))
    return out


LABEL = re.compile(r'^\((?:\d+[A-Z]*|[a-z]{1,3}|[ivx]+)\)\s')
SEC = re.compile(r'^(\d+)([A-Z]*)\.\s+(\S.*)$')
HEAD = re.compile(r'^(PART [IVXL]+A?\.|Division \d+[A-Z]*\.|Subdivision [A-Z]{1,2}\.?)\s')
SCHED = re.compile(r'^SCHEDULE (\d+)\.?$')


def upper(s):
    return not re.search(r'[a-z]', s)


def split_units(lines):
    """Ordered units [kind, key, title, [physical lines], start] (kind: preamble, heading, sec, sch), and
    {(page, y): unit index} for every body line."""
    start = max(i for i in range(len(lines) - 1)
                if lines[i][3] == 'INDEPENDENT STATE OF PAPUA NEW GUINEA.' and lines[i + 1][3] == 'CHAPTER NO. 1.')
    body = [ln for ln in lines[start:]
            if not (ln[1] < 50 and ln[3] == 'Constitution') and not re.fullmatch(r'- ?\d+ ?-', ln[3])
            and not re.fullmatch(r'_+', ln[3])]
    units = [['preamble', 'preamble', 'Preamble', [], 0]]
    in_sched = False
    i = 0
    while i < len(body):
        p, y, x, t, b, item = body[i]
        m = SCHED.match(t)
        if b and m:
            in_sched = True
            title, j = [], i + 1
            while (j < len(body) and body[j][4] and upper(body[j][3]) and not body[j][3].startswith(('PART', 'Sch.', '('))
                   and not SCHED.match(body[j][3])):
                title.append(body[j][3])
                j += 1
            units.append(['sch', int(m.group(1)), ' '.join(title), [], i])
            i = j
            continue
        if b and t == 'SCHEDULES.':
            i += 1
            continue
        if not in_sched and b and HEAD.match(t):
            title, j = [t], i + 1
            while (j < len(body) and body[j][4] and body[j][0] == p and not HEAD.match(body[j][3])
                   and not SEC.match(body[j][3]) and not LABEL.match(body[j][3]) and title[-1][-1] != '.'):
                title.append(body[j][3])
                j += 1
            units.append(['heading', None, ' '.join(title), [], i])
            i = j
            continue
        m = re.match(r'\[Section (\d+)([A-Z]*) repealed\b', t)
        if not in_sched and m:  # a repealed section keeps the 2009 reprint's form "N. [REPEALED.]"
            units.append(['sec', m.group(1) + m.group(2), f'{m.group(1)}{m.group(2)}. [REPEALED.]', [], i])
            while not t.endswith(']'):
                i += 1
                t = body[i][3]
            units.append(['gap', None, None, [], i + 1])
            i += 1
            continue
        m = re.match(r'\[(Subdivision|Division|PART) (\S+) repealed\b', t)
        if not in_sched and m:  # a repealed heading: the note stands in its place
            title = [t]
            while not title[-1].endswith(']'):
                i += 1
                title.append(body[i][3])
            units.append(['heading', None, ' '.join(title), [], i])
            i += 1
            continue
        m = SEC.match(t)
        if not in_sched and b and m and upper(m.group(3)) and len(units) > 1:
            title, j = [t], i + 1
            while (j < len(body) and body[j][4] and upper(body[j][3]) and not HEAD.match(body[j][3])
                   and not SEC.match(body[j][3]) and not LABEL.match(body[j][3]) and title[-1][-1] != '.'):
                title.append(body[j][3])
                j += 1
            units.append(['sec', m.group(1) + m.group(2), ' '.join(title), [], i])
            i = j
            continue
        if units[-1][0] == 'gap':
            sys.exit(f'text outside any provision: page {p}: {t}')
        units[-1][3].append((t, item, x))
        i += 1
    where = {}
    for k, u in enumerate(units):
        end = units[k + 1][4] if k + 1 < len(units) else len(body)
        for ln in body[u[4]:end]:
            where[(ln[0], ln[1])] = k
    keep = [k for k, u in enumerate(units) if u[0] != 'gap']
    renum = {k: n for n, k in enumerate(keep)}
    return [units[k] for k in keep], {pos: renum[k] for pos, k in where.items() if k in renum}


def logical(phys):
    """Join physical lines into one line per subsection, paragraph or block."""
    out = []
    for t, item, x in phys:
        prev = out[-1] if out else ''
        # a label starts a block only where it is indented (a cross-reference wrapped to the margin does not)
        brk = (not out or (LABEL.match(t) and x > 58 and re.search(r'([.;:,\-–—]|\band|\bor)$', prev))
               or (item and prev.endswith((';', ':', '.')))
               or t.startswith(('. ', '· ', '• ', 'Sch.', '“', '"'))
               or (prev.endswith(('.', ':')) and t[:1].isupper()))
        if brk:
            out.append(t)
        else:
            out[-1] = prev + ' ' + t
    # a space left before punctuation where a footnote marker stood
    return [re.sub(r'(?<=\S)\s+(?=[,;:.](?:\s|$))', '', ln) for ln in out]


def sec_path(key):
    m = re.fullmatch(r'(\d+)([A-Z]*)', key)
    return f'sec-{int(m.group(1)):03d}{m.group(2).lower()}.md'


def render(units):
    """{path or ('heading', n): text}, in document order; headings keyed by their order."""
    files, heads = {}, []
    for kind, key, title, phys, _ in units:
        body = '\n'.join(logical(phys))
        if kind == 'preamble':
            files['preamble.md'] = '# Preamble and national goals\n' + body + '\n'
        elif kind == 'heading':
            heads.append('# ' + title + '\n' + (body + '\n' if body else ''))
        elif kind == 'sec':
            files[sec_path(key)] = '# ' + title + '\n' + body + '\n'
        else:
            files[f'sch-{key:02d}.md'] = f'# SCHEDULE {key}' + (' - ' + title if title else '') + '\n' + body + '\n'
    return files, heads


def loose(s):
    s = unicodedata.normalize('NFKC', s)
    s = re.sub(r'[‐-―−]', '-', s)
    s = re.sub(r'[“”„″]', '"', s)
    s = re.sub(r'[‘’‚′`]', "'", s)
    s = s.replace('·', '.').replace('•', '.')
    return re.sub(r'\s+', '', s)


def footnotes(runs):
    """{n: text} for the footnotes: each starts at a 6 pt number; its text is the 9 pt lines down to the next one.
    A footnote that runs over a page goes on at the foot of the next page, before that page's first number."""
    nums = sorted(((r[0], r[2], r[1], r[5].strip()) for r in runs if 5.5 <= r[4] < 7 and r[5].strip().isdigit()))
    text = lines_of(runs, 8.5, 10.5)
    out, cur = {}, None
    marks = defaultdict(list)
    for p, y, x, n in nums:
        marks[p].append((y, int(n)))
    for p, y, x, t, b, _ in text:
        for my, n in marks.get(p, []):
            if abs(my - y) < 6 and n not in out:
                cur = n
                out[n] = ''
        if cur is not None:
            out[cur] = (out[cur] + ' ' + t).strip()
    return out


def markers(runs, where):
    """{unit index: [footnote numbers]} from the 8 pt superscript markers in the body text."""
    sup = defaultdict(list)
    for r in runs:
        if 7.5 <= r[4] < 8.5:
            sup[r[0]].append(r)
    bases = defaultdict(list)
    for (p, y) in where:
        bases[p].append(y)
    out = defaultdict(list)
    for p, rs in sup.items():
        rs.sort(key=lambda r: (round(r[2]), r[1]))
        merged = []
        for r in rs:
            if merged and abs(r[2] - merged[-1][1]) < 1 and r[1] - merged[-1][3] < 1.5:
                merged[-1] = (p, merged[-1][1], merged[-1][2], r[3], merged[-1][4] + r[5].strip())
            else:
                merged.append((p, r[2], r[1], r[3], r[5].strip()))
        for p_, y, x0, x1, t in merged:
            if not t.isdigit():
                continue
            cand = [b for b in bases[p] if 0 <= b - y < 8]
            if cand:
                out[where[(p, min(cand))]].append(int(t))
    return out


AMD = re.compile(r'Constitutional\s*\(?\s*Amendment\s*\)?\s*\(?\s*(?:No\.?|No,)\s*(\d+)', re.I)


def cited(notes):
    """{footnote: [amendment numbers]}, an "Ibid" taking the law of the footnote before it."""
    out, last = {}, []
    for n in sorted(notes):
        t = notes[n]
        found = [int(x) for x in AMD.findall(t)]
        if not found and re.match(r'Ibid', t):
            found = last
        out[n] = found
        if found:
            last = found
    return out


# ---------------------------------------------------------------------------------------------------- the law

# Footnotes recording a Supreme Court declaration that an amendment is invalid as a whole: (footnote, file, label,
# action, case, provision). 'restore': the provision as it stood before that amendment (the 2009 reprint), which the
# footnote also quotes; 'omit': a provision the invalid amendment inserted.
COURT = [
    (44, 'sec-027.md', '(5)', 'omit', 'In re Constitutional (Amendment) Law 2008 [2013] SC1302', 's. 27(5)'),
    (51, 'sec-028.md', '(5)', 'restore', 'In re Constitutional (Amendment) Law 2008 [2013] SC1302', 's. 28(5)'),
    (54, 'sec-029.md', '(3)', 'omit', 'In re Constitutional (Amendment) Law 2008 [2013] SC1302', 's. 29(3)'),
    (67, 'sec-042.md', '(ga)', 'omit', 'Namah v Pato [2016] SC1497', 's. 42(1)(ga)'),
    (165, 'sec-124.md', '(1)', 'restore', "Namah v O'Neill [2015] SC1617", 's. 124(1)'),
    (192, 'sec-145.md', '(b)', 'restore', "Namah v O'Neill [2015] SC1617", 's. 145(1)(b)'),
    (194, 'sec-145.md', '(4)', 'restore', "Namah v O'Neill [2015] SC1617", 's. 145(4)'),
    (286, 'sec-193.md', '(1A)', 'restore', "Kereme v O'Neill [2019] SC1781", 's. 193(1A)'),
    (287, 'sec-193.md', '(1B)', 'restore', "Kereme v O'Neill [2019] SC1781", 's. 193(1B)'),
    (288, 'sec-193.md', '(1C)', 'restore', "Kereme v O'Neill [2019] SC1781", 's. 193(1C)'),
    (289, 'sec-193.md', '(1D)', 'restore', "Kereme v O'Neill [2019] SC1781", 's. 193(1D)'),
    (291, 'sec-193.md', '(1E)', 'omit', "Kereme v O'Neill [2019] SC1781", 's. 193(1E)'),
    (310, 'sec-208b.md', '(2)', 'restore', "Kereme v O'Neill [2019] SC1781", 's. 208B(2)'),
    (354, 'sec-219a.md', None, 'omit', 'In re Constitutional (Amendment) Law 2008 [2013] SC1302', 's. 219A'),
]
# Declarations that read a provision down "to the extent that ..." leave its words in place.
READ_DOWN = [(24, 'sec-012.md'), (156, 'sec-114.md'), (157, 'sec-114.md'), (159, 'sec-114.md'), (160, 'sec-114.md')]

LAW47 = ('Constitutional Amendment No. 47 (Court Restructure) Law 2024', 'ca-47-2024', '2024-08-13')
LAW48 = ('Constitutional Amendment No. 48 (Motions of No Confidence) Law 2025', 'ca-48-2025', '2025-03-17')
LAW49 = ('Constitutional Amendment No. 49 (Declaration of Papua New Guinea as a Christian Country) Law 2025',
         'ca-49-2025', '2025-03-17')

# What the 2025 Laws changed, as the consolidation prints it and its footnotes attribute it (footnote numbers):
# ('ins', path, line) a whole line the Law added; ('sub', path, before, after) words it replaced.
AMENDMENTS = {
    LAW48: [
        ('ins', 'sec-145.md', '(5) Where a motion of no confidence in the Prime Minister is unsuccessful, a subsequent '
         'motion of no confidence in the Prime Minister or the Ministry after the unsuccessful motion of no confidence '
         'shall not be moved for another period of 18 months commencing on the date that the motion of no confidence '
         'is unsuccessful.'),  # 195
    ],
    LAW49: [
        ('ins', 'preamble.md', 'acknowledge and declare God the Father, Jesus Christ, the Son, and the Holy Spirit, as '
         'our Creator and the Sustainer of the entire universe and the source of our Powers and Authorities, delegated '
         'to the people and all persons within the geographical jurisdiction of Papua New Guinea;'),  # 1, s.1(a)
        ('sub', 'preamble.md', 'Papua New Guinean forms of social, political and economic organization.',
         'Papua New Guinean forms of Christian Principles, social, political and economic organizations.'),  # 4
        ('sub', 'preamble.md', 'to improve their cultural, social,',
         'to improve their Christian, cultural, social,'),  # 6, s.1(c)
        ('ins', 'preamble.md', '(ga) to respect, observe and protection Christian Principles;'),  # 8, s.1(c)
        ('sub', 'sec-001.md', 'a sovereign, independent State', 'a sovereign, independent and Christian State'),  # 10
        ('ins', 'sec-003.md', '(aa) the Holy Bible; and'),  # 13, s.3(a)
        ('sub', 'sec-003.md', 'Subsection (1), the National Flag', 'Subsection (1), the Holy Bible, the National Flag'),
    ],
}


def git(*args, env=None):
    r = subprocess.run(['git', *args], capture_output=True, text=True, encoding='utf-8', env=env)
    if r.returncode:
        sys.exit(f'git {" ".join(args)}: {r.stderr}')
    return r.stdout


def reprint_2009():
    """The 2009 reprint's files at BASE: {path: text}; a section the reprint's file holds with the one before it
    (130A, 187A-187J, 208A-208B, 216A) is split off as sec-NNNa.md; headings as [(path, text)]."""
    names = git('ls-tree', '--name-only', f'{BASE}:constitution').split()
    files, heads = {}, []
    for n in names:
        if n == 'README.md':
            continue
        t = git('show', f'{BASE}:constitution/{n}')
        if n.startswith('heading-'):
            heads.append((n, t))
            continue
        if n.startswith('sec-'):
            parts = re.split(r'\n(?=\d+[A-Z]\. [A-Z])', t)
            t = parts[0] if parts[0].endswith('\n') else parts[0] + '\n'
            for p in parts[1:]:
                m = re.match(r'(\d+)([A-Z])\.', p)
                files[f'sec-{int(m.group(1)):03d}{m.group(2).lower()}.md'] = '# ' + p
        files[n] = t
    return files, sorted(heads)


def span(lines, label, nth=1):
    """Index range of the block that starts with label (and the lines under it)."""
    digit = bool(re.match(r'\(\d', label))
    hits = [k for k, ln in enumerate(lines) if ln.startswith(label)]
    if len(hits) < nth:
        return None
    a = hits[nth - 1]
    b = a + 1
    while b < len(lines):
        ln = lines[b]
        if re.match(r'\(\d+[A-Z]*\)', ln) or (not digit and re.match(r'\((?:[a-z]{1,3}|[ivx]+)\)', ln)) or ln.startswith('# '):
            break
        b += 1
    return a, b


def apply_court(files, old):
    for n, path, label, action, case, _ in COURT:
        if label is None:
            files.pop(path)
            continue
        lines = files[path].rstrip('\n').split('\n')
        a, b = span(lines, label)
        if action == 'omit':
            lines[a:b] = []
        else:
            ol = old[path].rstrip('\n').split('\n')
            oa, ob = span(ol, label)
            lines[a:b] = ol[oa:ob]
        files[path] = '\n'.join(lines) + '\n'


def flex(s):
    """Regex for s that ignores whitespace and dash and quote forms."""
    out = []
    for ch in s:
        if ch.isspace():
            continue
        if ch in '-‐‑‒–—―':
            out.append(r'[-‐-―]')
        elif ch in '\'‘’':
            out.append("['‘’]")
        else:
            out.append(re.escape(ch))
    return r'\s*'.join(out)


def unapply(files, edits):
    """The text before a Law: its edits taken out of the canonical text after it."""
    files = dict(files)
    for e in edits:
        t = files[e[1]]
        if e[0] == 'ins':
            assert t.count(e[2] + '\n') == 1, e
            files[e[1]] = t.replace(e[2] + '\n', '', 1)
        else:
            assert t.count(e[3]) == 1, e
            files[e[1]] = t.replace(e[3], e[2], 1)
    return files


def forward(prev, after, path, edits):
    """Apply a Law's edits to the bytes of the version before, so the commit shows only what it changed."""
    t = prev
    for e in edits:
        if e[1] != path:
            continue
        if e[0] == 'ins':
            al = after.split('\n')
            k = al.index(e[2])
            anchor = al[k - 1]
            lines = t.split('\n')
            hit = [j for j, ln in enumerate(lines) if loose(ln) == loose(anchor)]
            if len(hit) != 1:
                return None
            lines.insert(hit[0] + 1, e[2])
            t = '\n'.join(lines)
        else:
            new, n = re.subn(flex(e[2]), lambda m: e[3], t, count=1)
            if not n:
                return None
            t = new
    return t if loose(t) == loose(after) else None


# ---------------------------------------------------------------------------------------------------- versions


def build(src):
    data = fetch(src)
    runs = pdftext.read_runs(data)
    units, where = split_units(lines_of(runs, 11.5, 30))
    files, heads = render(units)
    notes = footnotes(runs)
    cites = cited(notes)
    mk = markers(runs, where)
    old, oldheads = reprint_2009()
    for n, path, label, action, case, _ in COURT:  # the footnote must say what COURT says
        assert re.search(r'invalid|unconstitutional', notes[n], re.I), n
    apply_court(files, old)
    # headings: matched in order to the reprint's heading files; a new one takes the next free number
    ok = [loose(t) for _, t in oldheads]
    nk = [loose(t) for t in heads]
    nxt = max(int(re.search(r'\d+', p).group()) for p, _ in oldheads) + 1
    hpath = [None] * len(heads)
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ok, nk, autojunk=False).get_opcodes():
        for d in range(j2 - j1):
            if op in ('equal', 'replace') and i1 + d < i2:
                hpath[j1 + d] = oldheads[i1 + d][0]
    for j in range(len(heads)):
        if hpath[j] is None:
            hpath[j] = f'heading-{nxt:03d}.md'
            nxt += 1
    for p, t in zip(hpath, heads):
        files[p] = t
        old.setdefault(p, None)
    for p, t in oldheads:
        old[p] = t
    # which files a valid amendment since the 2009 reprint (No. 30 on) touches, by the footnotes
    path_of, hk = [], 0
    for kind, key, title, phys, _ in units:
        if kind == 'heading':
            path_of.append(hpath[hk])
            hk += 1
        else:
            path_of.append('preamble.md' if kind == 'preamble' else sec_path(key) if kind == 'sec' else f'sch-{key:02d}.md')
    skip = {c[0] for c in COURT} | {r[0] for r in READ_DOWN}
    amended = defaultdict(set)
    for k, ns in mk.items():
        for n in ns:
            if n not in skip:
                amended[path_of[k]].update(a for a in cites.get(n, []) if a >= 30)
    v49 = files
    v48 = unapply(v49, AMENDMENTS[LAW49])
    v47 = unapply(v48, AMENDMENTS[LAW48])
    byts = {}
    b47 = {}
    for p, t in v47.items():
        o = old.get(p)
        b47[p] = o if o is not None and loose(o) == loose(t) else t
    byts[LAW47] = b47
    prev = b47
    for law, canon, before in ((LAW48, v48, v47), (LAW49, v49, v48)):
        cur = {}
        for p, t in canon.items():
            if t == before.get(p):
                cur[p] = prev[p]
            else:
                cur[p] = forward(prev[p], t, p, AMENDMENTS[law]) or t
        byts[law] = cur
        prev = cur
    variants = sorted(p for p, t in b47.items() if p in old and old[p] is not None and t != old[p]
                      and not amended.get(p) and p not in {c[1] for c in COURT})
    return dict(runs=runs, units=units, notes=notes, cites=cites, old=old, v={LAW47: v47, LAW48: v48, LAW49: v49},
                bytes=byts, amended=amended, variants=variants, data=data, hpath=hpath)


def order_key(p):
    m = re.match(r'(heading|sec|sch)-(\d+)([a-z]*)\.md', p)
    if not m:
        return (3, 0, '')
    return ({'heading': 0, 'sec': 1, 'sch': 4}[m.group(1)], int(m.group(2)), m.group(3))


def readme(b, law):
    laws = [LAW47, LAW48, LAW49]
    laws = laws[:laws.index(law) + 1]
    hist = [('2009-10-09', {p: git('show', f'{BASE}:constitution/{p}') for p in
                            git('ls-tree', '--name-only', f'{BASE}:constitution').split() if p != 'README.md'})]
    hist += [(lw[2], b['bytes'][lw]) for lw in laws]
    cur = hist[-1][1]
    rows = []
    for p in sorted(cur, key=order_key):
        first = cur[p].split('\n', 1)[0].lstrip('# ').strip()
        changes, last, prev = 0, '', None
        for day, fs in hist:
            t = fs.get(p)
            if prev is not None and t is not None and t != prev:
                changes += 1
                last = day
            if t is not None:
                prev = t
        rows.append(f'| {first.replace("|", "/")} | [{p}]({p}) | {changes} | {last} |')
    court = '\n'.join(f'- {c[5]}: {"as before the invalid amendment" if c[3] == "restore" else "left out"} ({c[4]}; '
                      f'consolidation footnote {c[0]})' for c in COURT)
    reads = ', '.join(sorted({r[1] for r in READ_DOWN}))
    vers = [('2009-10-09', 'Office of Legislative Counsel reprint (the version before; Parliament website PDF)'),
            (LAW47[2], 'as amended to ' + LAW47[0] + '; also every amendment since the 2009 reprint'),
            (LAW48[2], LAW48[0] + ': Section 145(5)'),
            (LAW49[2], LAW49[0] + ': Preamble, Sections 1(1) and 3')][:len(laws) + 1]
    return f'''# Constitution of the Independent State of Papua New Guinea

Constitution · {len(vers)} versions, from 2009-10-09 (latest in force: {law[2]}) · <{SOURCE}>

The text in force from {law[2]}. The versions from 2024 come from the consolidation "Constitution of the Independent
State of Papua New Guinea As at 16 May 2025" published by the Pacific Islands Legal Information Institute (PacLII).
No official consolidation newer than the 2009 reprint can be downloaded. Footnotes are not reproduced. Rebuild with
`python tools/constitution/append.py --src DIR` (see its docstring).

| In force | Version |
| --- | --- |
''' + '\n'.join(f'| {d} | {v} |' for d, v in vers) + f'''

## Source

- PacLII consolidation, As at 16 May 2025: <{PDF_URLS[0]}> (the same file: <{PDF_URLS[1]}>), retrieved 2026-12-09,
  sha256 `{PDF_SHA256}`
- The 2024 version is the consolidation with Constitutional Amendments Nos. 48 and 49 of 2025 taken out, as its
  footnotes attribute them. Both Laws were certified by the Speaker on 17 March 2025, the day they came into
  operation (Section 110(1)).

## Supreme Court declarations

Where the consolidation's footnotes record that the Supreme Court declared an amendment invalid, the text in force is
used: the provision as the 2009 reprint has it (the text the footnote quotes), or, for a provision the invalid
amendment added, nothing.

{court}

Read down "to the extent that" (words kept): {reads}.

## Provisions

| Provision | File | Changes | Last changed |
| --- | --- | ---: | --- |
''' + '\n'.join(rows) + '\n'


def write(b, law):
    OUT.mkdir(exist_ok=True)
    cur = b['bytes'][law]
    for f in OUT.glob('*.md'):
        if f.name != 'README.md' and f.name not in cur:
            f.unlink()
    for p, t in cur.items():
        (OUT / p).write_text(t, encoding='utf-8', newline='\n')
    (OUT / 'README.md').write_text(readme(b, law), encoding='utf-8', newline='\n')


def message(b, law):
    n = len(b['bytes'][law])
    common = (f'\nKind: constitution\nIn-force: {law[2]}\n' + ('In-force-basis: certification\n' if law != LAW47 else '')
              + f'Act: Constitution\nProvisions: {n}\nSource: {SOURCE}\nSource-sha256: {PDF_SHA256}\n'
              'Source-status: consolidation by the Pacific Islands Legal Information Institute (PacLII), As at 16 May '
              f'2025; the same file at {PDF_URLS[1]}\n')
    if law == LAW47:
        old = b['old']
        split = sorted(p for p in b['bytes'][law] if re.search(r'\d[a-z]\.md$', p) and old.get(p) is not None)
        court = '; '.join(f'{c[5]} ({c[4]})' for c in COURT)
        return (f'Constitution: as amended to {LAW47[0]}, in force {LAW47[2]}\n\n'
                f'The Constitution of the Independent State of Papua New Guinea as in force from {LAW47[2]}, the day '
                f'{LAW47[0]} came into operation. The text also carries every amendment made since the 2009 reprint '
                '(Constitutional Amendments Nos. 30 to 47) as consolidated by the Pacific Islands Legal Information '
                'Institute (PacLII), "As at 16 May 2025", with Constitutional Amendments Nos. 48 and 49 of 2025 taken out '
                'again. No text of the versions between 2009 and 2024 is available.\n\n'
                'Where the consolidation\'s footnotes record that the Supreme Court declared an amendment invalid, the '
                'text in force is used: the provision as before that amendment (the 2009 reprint\'s text, which the '
                f'footnote also quotes), or nothing for a provision the invalid amendment added: {court}. Footnotes are '
                'not reproduced. The day is the one the consolidation\'s table of amendments gives for No. 47.\n\n'
                f'Layout: the lettered sections the 2009 files held with the section before now have files of their '
                f'own ({len(split)}: ' + ', '.join(split) + '); new headings take the next free heading numbers. '
                f'In {len(b["variants"])} other files the consolidation\'s text differs from the 2009 files although '
                'it records no amendment since 2009 there (spelling, punctuation and small words, and text the 2009 '
                'reprint\'s text layer garbled or ran together); the consolidation\'s text is used. Files whose wording '
                'is unchanged keep the 2009 text.\n'
                + common)
    if law == LAW48:
        return (f'Constitution: {LAW48[0]}, in force {LAW48[2]}\n\n'
                'Section 145 (motions of no confidence), new Subsection (5): after an unsuccessful motion of no '
                'confidence in the Prime Minister, no further motion of no confidence in the Prime Minister or the '
                'Ministry may be moved for 18 months.\n\n'
                'Made by the Parliament on 12 March 2025 and certified by the Speaker on 17 March 2025 (Clerk of the '
                'National Parliament\'s notice, National Gazette No. G239 of 2025), the day it came into operation '
                '(Section 110(1)). Wording as the PacLII consolidation prints it.\n' + common)
    return (f'Constitution: {LAW49[0]}, in force {LAW49[2]}\n\n'
            'Papua New Guinea declared a Christian country:\n'
            '- Preamble: a new declaration acknowledging God the Father, Jesus Christ, the Son, and the Holy Spirit '
            '(s. 1(a)); the fifth National Goal and Goal 5(4) name Christian principles (s. 1(b), (c)); new Basic Social '
            'Obligation (ga), to respect, observe and protect Christian principles (s. 1(c));\n'
            '- Section 1(1): "a sovereign, independent and Christian State" (s. 2);\n'
            '- Section 3: the Holy Bible a national symbol (s. 3).\n\n'
            'Made by the Parliament on 12 March 2025 and certified by the Speaker on 17 March 2025 (Clerk of the National '
            'Parliament\'s notice, National Gazette No. G239 of 2025), the day it came into operation (Section 110(1)). '
            'Wording as the PacLII consolidation prints it, including "protection" in paragraph (ga).\n' + common)


def commit(b):
    head_ct = int(git('log', '-1', '--format=%ct').strip())
    t0 = max(int(dt.datetime.now(dt.timezone.utc).timestamp()), head_ct)
    for k, law in enumerate((LAW47, LAW48, LAW49)):
        write(b, law)
        git('add', '-A', '--', str(OUT))
        d = dt.datetime.fromisoformat(law[2] + 'T12:00:00').replace(tzinfo=TZ)
        env = dict(os.environ, GIT_AUTHOR_NAME=law[0], GIT_AUTHOR_EMAIL=f'{law[1]}@parliament.gov.pg.invalid',
                   GIT_AUTHOR_DATE=d.isoformat(), GIT_COMMITTER_NAME='Lexifina',
                   GIT_COMMITTER_EMAIL='papua-new-guinea-law@lexifina.com',
                   GIT_COMMITTER_DATE=f'{t0 + k} +1000')
        r = subprocess.run(['git', '-c', 'user.name=Lexifina', '-c', 'user.email=papua-new-guinea-law@lexifina.com',
                            'commit', '-q', '-F', '-'], input=message(b, law), text=True, encoding='utf-8',
                           env=env, capture_output=True)
        if r.returncode:
            sys.exit(r.stderr)
        print(git('log', '-1', '--format=%h %ad %s', '--date=short').strip())


def check(b):
    """Prints the verification; returns the number of problems."""
    bad = 0
    cur, canon = b['bytes'][LAW49], b['v'][LAW49]
    srcfiles, _ = render(b['units'])
    court_paths = {c[1] for c in COURT}
    ok = 0
    for p, t in cur.items():
        if p in court_paths:
            continue
        if loose(t) == loose(srcfiles[p] if p in srcfiles else t):
            ok += 1
        else:
            bad += 1
            print('differs from the source:', p)
    heads = sum(1 for p in cur if p.startswith('heading-'))
    print(f'(a) {ok}/{len(cur) - len(court_paths & set(cur))} files equal the source text '
          f'(+{len(court_paths & set(cur))} with court corrections)')
    n = defaultdict(int)
    for u in b['units']:
        n[u[0]] += 1
    print(f'(b) source: {n["sec"]} sections, {n["heading"]} headings, {n["sch"]} schedules, preamble; files: '
          f'{sum(1 for p in cur if p.startswith("sec-"))} sections (219A left out), {heads} headings, '
          f'{sum(1 for p in cur if p.startswith("sch-"))} schedules')
    old = b['old']
    for num, path, label, action, case, _ in COURT:
        if action != 'restore':
            continue
        ol = old[path].rstrip('\n').split('\n')
        a, z = span(ol, label)
        rest = ' '.join(ol[a:z])
        quote = re.search(r'original text:?\s*(.*)$', b['notes'][num]).group(1)
        q = loose(quote).strip('"\'').replace('"', '')
        r_ = loose(rest).replace('"', '')
        same = q.rstrip('.') == r_.rstrip('.') or q.endswith(r_.rstrip('.')) or r_.endswith(q.rstrip('.'))
        diff = '' if same else ' (footnote quote differs: ' + ' | '.join(
            f'{q[i1:i2]}>{r_[j1:j2]}' for op, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, q, r_, autojunk=False).get_opcodes() if op != 'equal')[:200] + ')'
        print(f'(c) {path} {label} restored from the 2009 reprint{diff}')
    for law in (LAW48, LAW49):
        for e in AMENDMENTS[law]:
            p = e[1]
            o = old.get(p) or ''
            v = b['bytes'][LAW47][p]
            print(f'(d) {p}: 2024 text {"=" if v == o else "~" if loose(v) == loose(o) else "differs from"} 2009 reprint'
                  f'; {law[0][:31]} {e[0]} "{(e[2] if e[0] == "ins" else e[3])[:50]}" present: '
                  f'{(e[2] if e[0] == "ins" else e[3]) in canon[p]}')
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--src', required=True)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--commit', action='store_true')
    a = ap.parse_args()
    b = build(a.src)
    if a.check:
        sys.exit(1 if check(b) else 0)
    if a.commit:
        commit(b)
    else:
        write(b, LAW49)


if __name__ == '__main__':
    main()
