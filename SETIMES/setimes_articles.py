#!/usr/bin/env python3
"""
setimes_articles.py -- split the SETIMES documents into news articles.

OPUS SETIMES (v2) has one document per language pair and language
(e.g. bg/setimes.bg-en.xml), a plain sequence of <s> elements: all articles
of the Southeast European Times concatenated, without any markup of article
boundaries.  Articles do have a fixed layout, though:

    <title>                         (no final punctuation)
    <subtitle(s)>                   (one or two sentences)
    By NAME for Southeast European Times in CITY -- 21/05/09     (byline)
    or (Source1, Source2 - 24/04/08; Source3 - 23/04/08)          (sources)
    <photo caption> [Getty Images]
    <body>
    (Various sources - 21/07/08 - 28/07/08)   (only at the end of news briefs)

The byline / source line ends with a date (dd/mm/yy) in all languages.  This
script finds these date lines on both sides (mapped through the sentence
alignment, so that both sides get the same boundaries), takes the closest
sentence without final punctuation in the up to --max-head sentences before
the date line as the title, i.e. the start of the article (a date line
without such a title before it is a source line at the end of an article, so
the next article starts after it), and writes both
documents again with <article id="N"> elements around the sentences of each
article.  Sentence ids are not changed, so the OPUS alignment still applies:

  setimes_articles.py xml/bg-en.xml.gz -z raw/bg.zip -z raw/en.zip -o docs

writes docs/bg/setimes.bg-en.xml.gz and docs/en/setimes.bg-en.xml.gz.  Then
opus_paragraphs.py --group-tag article --group-key id --unit group ... -d docs
joins aligned sentences within an article.

Requires only the Python standard library.
"""

import argparse
import gzip
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from xml.sax.saxutils import escape, quoteattr

DATE_LINE = re.compile(r"\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{2}(?:\d{2})?\s*\)?\s*\.?\s*$")
FINAL_PUNCT = re.compile(r"[.!?…:;\"'”“»«)\]]\s*$")


def doc_key(path):
    if path.endswith(".gz"):
        path = path[:-3]
    return re.sub(r"^(?:.*?/)?raw/", "", path)


def read_sents(fileobj):
    sents = []
    for _, elem in ET.iterparse(fileobj):
        if elem.tag == "s":
            sents.append((elem.get("id"), " ".join("".join(elem.itertext()).split())))
            elem.clear()
    return sents


def open_doc(name, zips, dirs):
    key = doc_key(name)
    for d in dirs:
        for cand in (key, key + ".gz"):
            p = os.path.join(d, cand)
            if os.path.isfile(p):
                return gzip.open(p, "rb") if p.endswith(".gz") else open(p, "rb")
    for zpath in zips:
        z = zipfile.ZipFile(zpath)
        for member in z.namelist():
            if member.endswith(".xml") and doc_key(member) == key:
                return z.open(member)
    raise FileNotFoundError(name)


def iter_groups(path):
    links = []
    with gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb") as fh:
        for event, elem in ET.iterparse(fh, events=("start", "end")):
            if event == "start":
                if elem.tag == "linkGrp":
                    links = []
                continue
            if elem.tag == "link":
                s, _, t = elem.get("xtargets", ";").partition(";")
                links.append((s.split(), t.split()))
                elem.clear()
            elif elem.tag == "linkGrp":
                yield dict(elem.attrib), links
                elem.clear()


def article_starts(src, trg, links, max_head):
    """Start indices of articles on both sides (lists of equal length)."""
    spos = {sid: i for i, (sid, _) in enumerate(src)}
    tpos = {sid: i for i, (sid, _) in enumerate(trg)}
    # non-empty links as (first src index, first trg index), in order
    pairs = []
    t2s = {}
    for s, t in links:
        si = [spos[x] for x in s if x in spos]
        ti = [tpos[x] for x in t if x in tpos]
        if si and ti:
            pairs.append((min(si), min(ti)))
            for x in ti:
                t2s[x] = min(si)
    # date lines on either side, as source positions
    dates = {i for i, (_, text) in enumerate(src) if len(text) < 300 and DATE_LINE.search(text)}
    dates |= {t2s[i] for i, (_, text) in enumerate(trg)
              if i in t2s and len(text) < 300 and DATE_LINE.search(text)}
    starts = set()
    no_title = 0
    for d in sorted(dates):
        start = None
        for j in range(d - 1, max(d - 1 - max_head, -1), -1):
            if not FINAL_PUNCT.search(src[j][1]):
                start = j
                break
        if start is None:
            # no title before it: a source line at the end of an article,
            # e.g. "(Various sources – 21/07/08 - 28/07/08)" after news
            # briefs; the next article starts after it
            no_title += 1
            if d + 1 < len(src):
                starts.add(d + 1)
            continue
        starts.add(start)
    starts = sorted(starts | {0})
    # map source starts to target starts through the links
    s_starts, t_starts = [], []
    k = 0
    for b in starts:
        while k < len(pairs) and pairs[k][0] < b:
            k += 1
        if k == len(pairs):
            break
        tb = pairs[k][1] if b else 0
        if t_starts and tb <= t_starts[-1]:
            continue
        s_starts.append(b)
        t_starts.append(tb)
    return s_starts, t_starts, len(dates), no_title


def write_doc(path, sents, starts):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    bounds = set(starts)
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n<text>\n')
        art = 0
        for i, (sid, text) in enumerate(sents):
            if i in bounds:
                if art:
                    f.write("</article>\n")
                art += 1
                f.write('<article id="%d">\n' % art)
            elif i == 0:
                art += 1
                f.write('<article id="%d">\n' % art)
            f.write(" <s id=%s>%s</s>\n" % (quoteattr(sid), escape(text)))
        if art:
            f.write("</article>\n")
        f.write("</text>\n")
    os.replace(tmp, path)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("alignment", help="XCES Align file, e.g. xml/bg-en.xml.gz")
    p.add_argument("-z", "--zip", action="append", default=[],
                   help="OPUS raw zip file(s) with the documents")
    p.add_argument("-d", "--dir", action="append", default=[],
                   help="directory with the documents")
    p.add_argument("-o", "--out", required=True, help="output directory")
    p.add_argument("--max-head", type=int, default=4,
                   help="title and subtitles: at most this many sentences "
                        "before the date line")
    opts = p.parse_args(argv)
    for attrs, links in iter_groups(opts.alignment):
        sdoc, tdoc = attrs["fromDoc"], attrs["toDoc"]
        with open_doc(sdoc, opts.zip, opts.dir) as f:
            src = read_sents(f)
        with open_doc(tdoc, opts.zip, opts.dir) as f:
            trg = read_sents(f)
        s_starts, t_starts, ndates, no_title = article_starts(src, trg, links, opts.max_head)
        write_doc(os.path.join(opts.out, doc_key(sdoc) + ".gz"), src, s_starts)
        write_doc(os.path.join(opts.out, doc_key(tdoc) + ".gz"), trg, t_starts)
        print("%s / %s: %d / %d sentences, %d date lines, %d articles "
              "(%d at the end of an article)" % (
                  sdoc, tdoc, len(src), len(trg), ndates, len(s_starts), no_title),
              file=sys.stderr)


if __name__ == "__main__":
    main()
