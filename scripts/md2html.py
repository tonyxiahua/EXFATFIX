#!/usr/bin/env python3
"""md2html.py IN.md OUT.html - the small Markdown subset the SOP uses, to a self-contained HTML page.

Headings (#, ##, ###), paragraphs, lists (-, 1.) with one nested level, tables, ``` code blocks,
inline `code`, **bold**, [links](url), "> " for something to mind, and ![what it shows](picture.jpg) on a line of its own: the picture goes into
the page itself, and so does picture_深色.jpg, which is shown instead where the Mac is dark.  Adds a table of contents built from the ## headings.
"""
import base64, html, os, re, sys

CSS = """
/* the colours of the app, light and dark (Sources/ExFATDoctorApp/Palette.swift; design/设计与动效规范.md, its first chapter) */
:root { color-scheme: light dark; --ink:#1d1d1f; --ink2:#66666b; --link:#0a5fd6; --line:rgba(0,0,0,.1);
        --sheet:#f6f7f9; --paper:#ffffff; --mind:rgba(255,141,40,.14); --warm:#a84a00; }
@media (prefers-color-scheme: dark) {
  :root { --ink:#f2f2f4; --ink2:#a6a6ad; --link:#62adff; --line:rgba(255,255,255,.12);
          --sheet:#28282c; --paper:#1d1d20; --mind:rgba(255,154,60,.14); --warm:#ffb065; }
}
body { font: 15px/1.7 -apple-system, system-ui, "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", sans-serif;
       color: var(--ink); background: var(--paper); max-width: 820px; margin: 0 auto; padding: 28px 28px 80px;
       -webkit-font-smoothing: antialiased; }
h1 { font-size: 26px; font-weight: 700; line-height: 1.27; margin: 8px 0 4px; }
h2 { font-size: 20px; font-weight: 700; line-height: 1.4; margin: 40px 0 12px; padding-top: 24px; border-top: 1px solid var(--line); }
h3 { font-size: 16px; font-weight: 600; margin: 28px 0 8px; }
p, li { margin: 8px 0; }
ul, ol { padding-left: 1.6em; }
li::marker { color: var(--ink2); }
strong { font-weight: 600; }
code { font: 500 13px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; background: var(--sheet);
       padding: 1px 6px; border-radius: 6px; }
pre { background: var(--sheet); padding: 14px 16px; border-radius: 14px; overflow-x: auto; }
pre code { padding: 0; background: none; font-size: 12.5px; font-weight: 400; line-height: 1.6; }
table { border-collapse: separate; border-spacing: 0; margin: 12px 0 16px; width: 100%; font-size: 14px;
        background: var(--sheet); border-radius: 14px; overflow: hidden; }
th, td { padding: 9px 14px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--line); }
td:first-child { min-width: 8.5em; font-weight: 500; }
tbody tr:last-child td { border-bottom: none; }
th { font-weight: 500; font-size: 13px; color: var(--ink2); }
td code { background: none; padding: 0; }
a { color: var(--link); text-decoration: none; }
a:hover { text-decoration: underline; text-underline-offset: 3px; }
.toc { background: var(--sheet); border-radius: 14px; padding: 16px 20px; margin: 20px 0 8px; font-size: 14px; }
.toc strong { font-size: 13px; color: var(--ink2); font-weight: 500; }
.toc ol { margin: 6px 0 0; padding: 0; list-style: none; } .toc li { margin: 2px 0; }      /* the headings bring their own numbers */
.version { color: var(--ink2); }
.mind { background: var(--mind); border-radius: 14px; padding: 14px 20px; margin: 16px 0 8px; }
.mind strong { color: var(--warm); }
figure { margin: 16px 0; }
figure img { display: block; width: 100%; height: auto; border-radius: 18px; box-shadow: 0 0 0 1px var(--line); }
figcaption { margin-top: 8px; font-size: 13px; color: var(--ink2); text-align: center; }
"""


def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r'`([^`]+)`', lambda m: '<code>%s</code>' % m.group(1), s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', r'<a href="\2">\1</a>', s)
    return s


def data_uri(path):
    kind = {'.png': 'png', '.jpg': 'jpeg', '.jpeg': 'jpeg'}[os.path.splitext(path)[1].lower()]
    with open(path, 'rb') as f:
        return 'data:image/%s;base64,%s' % (kind, base64.b64encode(f.read()).decode('ascii'))


def picture(said, path):
    """A picture with its words under it; a picture that is missing stops the build."""
    stem, ext = os.path.splitext(path)
    dark = stem + '_深色' + ext
    other = '<source media="(prefers-color-scheme: dark)" srcset="%s">' % data_uri(dark) if os.path.exists(dark) else ''
    return ('<figure><picture>%s<img alt="%s" src="%s"></picture><figcaption>%s</figcaption></figure>'
            % (other, html.escape(said), data_uri(path), inline(said)))


def convert(md, folder='.'):
    lines = md.split('\n')
    out, toc = [], []
    i = 0
    title = 'SOP'
    while i < len(lines):
        line = lines[i]
        if line.startswith('```'):
            j = i + 1
            buf = []
            while j < len(lines) and not lines[j].startswith('```'):
                buf.append(html.escape(lines[j], quote=False))
                j += 1
            out.append('<pre><code>%s</code></pre>' % '\n'.join(buf))
            i = j + 1
            continue
        m = re.match(r'^(#{1,4})\s+(.*)$', line)
        if m:
            level, text = len(m.group(1)), m.group(2).strip()
            hid = 'h%d' % len(out)
            if level == 1:
                title = text
            if level == 2:
                toc.append((hid, text))
            out.append('<h%d id="%s">%s</h%d>' % (level, hid, inline(text), level))
            i += 1
            continue
        m = re.match(r'^!\[([^\]]*)\]\(([^)\s]+)\)\s*$', line)
        if m:
            out.append(picture(m.group(1), os.path.join(folder, m.group(2))))
            i += 1
            continue
        if line.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                rows.append([c.strip() for c in lines[i].strip().strip('|').split('|')])
                i += 1
            head, body = rows[0], [r for r in rows[1:] if not all(re.match(r'^:?-+:?$', c) for c in r)]
            t = ['<table><thead><tr>' + ''.join('<th>%s</th>' % inline(c) for c in head) + '</tr></thead><tbody>']
            for r in body:
                t.append('<tr>' + ''.join('<td>%s</td>' % inline(c) for c in r) + '</tr>')
            t.append('</tbody></table>')
            out.append(''.join(t))
            continue
        if re.match(r'^(\s*)(-|\d+\.)\s+', line):
            out.append(parse_list(lines, i))
            i = parse_list.end
            continue
        if not line.strip():
            i += 1
            continue
        if line.startswith('> '):
            buf = []
            while i < len(lines) and lines[i].startswith('>'):
                buf.append(lines[i][1:].strip())
                i += 1
            out.append('<p class="mind">%s</p>' % inline(''.join(buf)))
            continue
        buf = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r'^(#|\||```|> |!\[|\s*(-|\d+\.)\s)', lines[i]):
            buf.append(lines[i].strip())
            i += 1
        p = inline(''.join(buf))
        if p.startswith('版本 '):
            out.append('<p class="version">%s</p>' % p)
        else:
            out.append('<p>%s</p>' % p)
    toc_html = '<nav class="toc"><strong>目录</strong><ol>' + ''.join('<li><a href="#%s">%s</a></li>' % (h, inline(t)) for h, t in toc) + '</ol></nav>'
    # table of contents right after the version line, and after what is to be minded first of all
    for k, frag in enumerate(out):
        if frag.startswith('<p class="version">'):
            k += 1
            while k < len(out) and out[k].startswith('<p class="mind">'):
                k += 1
            out.insert(k, toc_html)
            break
    return ('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>\n%s\n</body></html>\n'
            % (html.escape(title), CSS, '\n'.join(out)))


def parse_list(lines, i):
    """Parse a list starting at lines[i]; nested items are indented by 2 or more spaces.  Sets parse_list.end."""
    def kind(l):
        return 'ol' if re.match(r'^\s*\d+\.\s', l) else 'ul'
    base_indent = len(lines[i]) - len(lines[i].lstrip())
    tag = kind(lines[i])
    items = []
    while i < len(lines):
        l = lines[i]
        m = re.match(r'^(\s*)(-|\d+\.)\s+(.*)$', l)
        if not m:
            break
        ind = len(m.group(1))
        if ind < base_indent:
            break
        if ind > base_indent:
            sub = parse_list(lines, i)
            i = parse_list.end
            if items:
                items[-1] += sub
            continue
        items.append(inline(m.group(3)))
        i += 1
        # continuation lines of the same item
        while i < len(lines) and lines[i].strip() and not re.match(r'^\s*(-|\d+\.)\s', lines[i]) and lines[i].startswith(' ' * (base_indent + 2)):
            items[-1] += inline(' ' + lines[i].strip())
            i += 1
    parse_list.end = i
    return '<%s>%s</%s>' % (tag, ''.join('<li>%s</li>' % it for it in items), tag)


if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding='utf-8') as f:
        page = convert(f.read(), os.path.dirname(os.path.abspath(src)))
    with open(dst, 'w', encoding='utf-8') as f:
        f.write(page)
    print('wrote', dst)
