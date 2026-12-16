#!/usr/bin/env python3
"""
opus_paragraphs.py -- aligned paragraphs from OPUS corpora with paragraph
markup (e.g. Europarl: <CHAPTER>, <SPEAKER> and <P>), consistent with the OPUS
sentence alignment.

The OPUS sentence alignment (XCES Align, one <linkGrp> per document pair)
links sentences; the documents (OPUS raw XML) say which paragraph and which
speaker turn every sentence belongs to.  For each document pair:

  1. every non-empty link connects the paragraphs of its source sentences with
     the paragraphs of its target sentences; the connected components of this
     graph are the smallest paragraph groups that no link crosses ("beads").
     Most beads are 1:1 paragraph pairs; n:m beads appear where the two
     languages split paragraphs differently.
  2. a bead is kept only if it is consistent with the sentence alignment:
       - every sentence of its paragraphs is covered by a non-empty link
         (no 1:0 / 0:1 links, no sentences left out of the alignment),
       - its paragraphs are consecutive on both sides, and
       - it does not cross another bead (beads are in the same order on both
         sides).
  3. --unit paragraph (default) writes every kept bead as one segment;
     --unit speaker joins consecutive beads of the same speaker turn (same
     speaker on both sides, nothing left out in between) into segments of at
     most --max-size tokens, so that speeches become longer documents.

     --unit group is the same as --unit speaker (any group element, e.g. a
     section, an article or a sura); --unit doc joins consecutive beads of the
     whole document pair (for corpora without paragraph markup, e.g. TED2020
     talks or Tanzil suras, where a "paragraph" is one line or verse).

Paragraphs without sentences are ignored.  Sentences outside any paragraph
element form implicit paragraphs (one per run of such sentences).

Markup is configurable, so the tool works for many OPUS corpora:
  --para-tag, --group-tag, --chapter-tag   element names
  --para-from-id REGEX                     paragraphs from sentence ids instead
                                           of elements (group 1 = paragraph key,
                                           e.g. EMEA 's12.3' -> block 12)
  --group-from-id REGEX                    groups from sentence ids (e.g. Tanzil
                                           's2.255' -> sura 2)
Tokenized OPUS XML (<w> elements, e.g. EUbookshop xml/xx.zip) works too: the
words are joined with spaces, and --detokenize (needs sacremoses) puts them
back together with the Moses detokenizer.

Documents are read from directories (plain or .gz), from the OPUS
per-language zip files (e.g. OPUS-Europarl/v8/raw/de.zip), or from such zip
files on a web server (http(s) URL, read with range requests, so only the
needed documents are transferred).

Requires only the Python standard library (Python >= 3.8).
"""

import argparse
import gzip
import io
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, OrderedDict

NO_SPACE_LANGS = {"zh", "ja", "th", "lo", "km", "my", "bo", "dz"}
CJK_CHARS_PER_TOKEN = 1.5

# ---------------------------------------------------------------------------
# documents
# ---------------------------------------------------------------------------


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


class Doc(object):
    """Sentences, paragraphs, speaker turns (groups) and chapters of a document.

    sents:  sid -> (text, paragraph index)
    paras:  list of {"id", "group", "chapter", "sids"} (in document order)
    groups: list of attribute dicts of the group elements (speaker turns)
    """

    def __init__(self):
        self.sents = {}
        self.paras = []
        self.groups = []


def read_doc(fileobj, para_tags, group_tags, chapter_tags, para_re=None,
             group_re=None):
    doc = Doc()
    group = None        # index of the open group element
    chapter = None      # id of the open chapter element
    para = None         # index of the open paragraph
    implicit = None     # index of the current implicit paragraph
    id_para = None      # (key, index) of the last paragraph from sentence ids
    id_group = None     # (key, index) of the last group from sentence ids
    depth_s = 0
    for event, elem in ET.iterparse(fileobj, events=("start", "end")):
        tag = _local(elem.tag)
        if event == "start":
            if tag in para_tags and para_re is None:
                doc.paras.append({"id": elem.get("id", elem.get("n")),
                                  "group": group, "chapter": chapter, "sids": []})
                para = len(doc.paras) - 1
                implicit = None
            elif tag in group_tags and group_re is None:
                doc.groups.append(dict(elem.attrib))
                group = len(doc.groups) - 1
                implicit = None
            elif tag in chapter_tags:
                chapter = elem.get("ID", elem.get("id", elem.get("n", elem.get("type"))))
                implicit = None
            elif tag == "s":
                depth_s += 1
            continue
        # end events
        if tag == "s":
            depth_s -= 1
            if depth_s:
                continue
            sid = elem.get("id")
            text = " ".join("".join(elem.itertext()).split())
            if group_re is not None:
                m = group_re.search(sid or "")
                gkey = m.group(1) if m else None
                if gkey is None:
                    group = None
                elif id_group is None or id_group[0] != gkey:
                    doc.groups.append({"id": gkey})
                    id_group = (gkey, len(doc.groups) - 1)
                    group = id_group[1]
            if para_re is not None:
                m = para_re.search(sid or "")
                pkey = m.group(1) if m else sid
                if id_para is None or id_para[0] != pkey or \
                        doc.paras[id_para[1]]["group"] != group:
                    doc.paras.append({"id": pkey, "group": group,
                                      "chapter": chapter, "sids": []})
                    id_para = (pkey, len(doc.paras) - 1)
                pi = id_para[1]
            elif para is None:
                if implicit is None:
                    doc.paras.append({"id": None, "group": group,
                                      "chapter": chapter, "sids": []})
                    implicit = len(doc.paras) - 1
                pi = implicit
            else:
                pi = para
            doc.paras[pi]["sids"].append(sid)
            doc.sents[sid] = (text, pi)
            elem.clear()
        elif tag in para_tags and para_re is None:
            para = None
            elem.clear()
        elif tag in group_tags and group_re is None:
            group = None
            implicit = None
        elif tag in chapter_tags:
            chapter = None
            implicit = None
            id_para = None
    return doc


def _doc_key(path):
    """Normalise a document path: drop .gz and everything up to raw/ or xml/
    ('Europarl/raw/de/ep-00-01-17.xml' and 'de/ep-00-01-17.xml.gz' both give
    'de/ep-00-01-17.xml')."""
    if path.endswith("/"):
        return None
    if path.endswith(".gz"):
        path = path[:-3]
    if not path.endswith(".xml"):
        return None
    return re.sub(r"^(?:.*?/)?(?:raw|xml|docs)/", "", path)


class HTTPRangeFile(io.RawIOBase):
    """Read-only seekable file over HTTP range requests."""

    def __init__(self, url, retries=5):
        self.url = url
        self.pos = 0
        self.retries = retries
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=120) as r:
            self.size = int(r.headers["Content-Length"])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        if whence == 0:
            self.pos = offset
        elif whence == 1:
            self.pos += offset
        else:
            self.pos = self.size + offset
        return self.pos

    def readinto(self, b):
        n = min(len(b), self.size - self.pos)
        if n <= 0:
            return 0
        rng = "bytes=%d-%d" % (self.pos, self.pos + n - 1)
        for attempt in range(self.retries):
            try:
                req = urllib.request.Request(self.url, headers={"Range": rng})
                with urllib.request.urlopen(req, timeout=300) as r:
                    data = r.read()
                break
            except OSError:
                if attempt == self.retries - 1:
                    raise
                time.sleep(2 ** attempt)
        data = data[:n]
        b[:len(data)] = data
        self.pos += len(data)
        return len(data)


def open_zip(path):
    if path.startswith("http://") or path.startswith("https://"):
        return zipfile.ZipFile(io.BufferedReader(HTTPRangeFile(path),
                                                 buffer_size=1 << 16))
    return zipfile.ZipFile(path)


_DETOK = {}


def _detokenizer(lang):
    """Moses detokenizer (sacremoses) for tokenized OPUS XML."""
    lang = (lang or "en").split("_")[0].split("-")[0].lower()
    if lang not in _DETOK:
        try:
            from sacremoses import MosesDetokenizer
        except ImportError:
            sys.exit("--detokenize needs sacremoses (pip install sacremoses)")
        _DETOK[lang] = MosesDetokenizer(lang=lang)
    return _DETOK[lang]


class DocTooLarge(Exception):
    pass


class DocStore(object):
    """Find documents in directories (paths as in fromDoc/toDoc, .gz optional)
    or zip files (any member whose normalised path matches)."""

    def __init__(self, dirs=(), zips=(), tags=None, max_doc_sents=0,
                 detokenize=False):
        self.max_doc_sents = max_doc_sents
        self.detokenize = detokenize
        self.dirs = list(dirs)
        self.zip_paths = list(zips)
        self.tags = tags
        self._zips = None
        self._index = None
        self._cache = OrderedDict()

    def _open_zips(self):
        if self._zips is not None:
            return
        self._zips, self._index = [], {}
        for zi, path in enumerate(self.zip_paths):
            z = open_zip(path)
            self._zips.append(z)
            for name in z.namelist():
                key = _doc_key(name)
                if key:
                    self._index.setdefault(key, (zi, name))

    def open(self, doc):
        for d in self.dirs:
            cands = [doc, doc[:-3]] if doc.endswith(".gz") else [doc, doc + ".gz"]
            for cand in cands:
                p = os.path.join(d, cand)
                if os.path.isfile(p):
                    return gzip.open(p, "rb") if p.endswith(".gz") else open(p, "rb")
        if self.zip_paths:
            self._open_zips()
            hit = self._index.get(_doc_key(doc))
            if hit:
                zi, name = hit
                data = self._zips[zi].read(name)
                if name.endswith(".gz"):
                    data = gzip.decompress(data)
                return io.BytesIO(data)
        raise FileNotFoundError(doc)

    def load(self, doc):
        if doc in self._cache:
            self._cache.move_to_end(doc)
            return self._cache[doc]
        with self.open(doc) as f:
            d = read_doc(f, *self.tags)
        if self.max_doc_sents and len(d.sents) > self.max_doc_sents:
            raise DocTooLarge(doc)
        if self.detokenize:
            detok = _detokenizer(lang_of(doc))
            d.sents = {sid: (detok.detokenize(text.split()), pi)
                       for sid, (text, pi) in d.sents.items()}
        self._cache[doc] = d
        if len(self._cache) > 8:
            self._cache.popitem(last=False)
        return d


# ---------------------------------------------------------------------------
# alignment
# ---------------------------------------------------------------------------

def iter_linkgroups(fileobj):
    """Yield (attrs, [(xtargets, [src ids], [trg ids]), ...]) per linkGrp.

    Robust against linkGrps without an end tag (EUbookshop v2 alignments
    have many): a new <linkGrp> ends the open one, and a file that ends
    without </cesAlign> or with unclosed elements is accepted."""
    attrs, links = None, []
    try:
        for event, elem in ET.iterparse(fileobj, events=("start", "end")):
            if event == "start":
                if elem.tag == "linkGrp":
                    if attrs is not None:
                        yield attrs, links
                    attrs, links = dict(elem.attrib), []
                continue
            if elem.tag == "link":
                xt = elem.get("xtargets", ";")
                s, _, t = xt.partition(";")
                links.append((xt, s.split(), t.split()))
                elem.clear()
            elif elem.tag == "linkGrp":
                if attrs is not None and attrs.get("fromDoc") == elem.get("fromDoc") \
                        and attrs.get("toDoc") == elem.get("toDoc"):
                    yield attrs, links
                    attrs, links = None, []
                elem.clear()
    except ET.ParseError:
        pass
    if attrs is not None:
        yield attrs, links


def open_any(path):
    if path == "-":
        return sys.stdin.buffer
    return gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")


def lang_of(doc):
    parts = doc.split("/")
    return parts[0] if len(parts) > 1 else None


def text_size(texts, lang):
    text = " ".join(texts)
    base = (lang or "").split("_")[0].split("-")[0].lower()
    if base in NO_SPACE_LANGS:
        return len("".join(text.split())) / CJK_CHARS_PER_TOKEN
    return len(text.split())


# ---------------------------------------------------------------------------
# paragraph beads
# ---------------------------------------------------------------------------

class UnionFind(object):
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def find_beads(src, trg, links, stats):
    """Return the beads of a document pair, in source order.

    Each bead: {"s": [para idx], "t": [para idx], "links": [link], "ok": bool,
    "why": reason when not ok}.
    """
    uf = UnionFind()
    aligned_s, aligned_t = set(), set()
    comp_links = []
    for link in links:
        xt, sids, tids = link
        if not sids or not tids:
            continue
        try:
            sp = [src.sents[i][1] for i in sids]
            tp = [trg.sents[i][1] for i in tids]
        except KeyError:
            stats["bad_ids"] += 1
            continue
        nodes = [("s", p) for p in sp] + [("t", p) for p in tp]
        for n in nodes[1:]:
            uf.union(nodes[0], n)
        aligned_s.update(sids)
        aligned_t.update(tids)
        comp_links.append((nodes[0], link))

    comps = {}
    for node, link in comp_links:
        root = uf.find(node)
        c = comps.get(root)
        if c is None:
            c = comps[root] = {"s": set(), "t": set(), "links": []}
        c["links"].append(link)
    for node in list(uf.parent):
        side, p = node
        root = uf.find(node)
        if root in comps:
            comps[root][side].add(p)

    # positions among the non-empty paragraphs (empty ones are ignored)
    spos = {p: i for i, p in enumerate(
        [i for i, par in enumerate(src.paras) if par["sids"]])}
    tpos = {p: i for i, p in enumerate(
        [i for i, par in enumerate(trg.paras) if par["sids"]])}

    beads = []
    for c in comps.values():
        s, t = sorted(c["s"]), sorted(c["t"])
        b = {"s": s, "t": t, "links": c["links"], "ok": True, "why": None,
             "s_range": (spos[s[0]], spos[s[-1]]),
             "t_range": (tpos[t[0]], tpos[t[-1]])}
        if (b["s_range"][1] - b["s_range"][0] + 1 != len(s)
                or b["t_range"][1] - b["t_range"][0] + 1 != len(t)):
            b["ok"], b["why"] = False, "noncontiguous"
        elif any(i not in aligned_s for p in s for i in src.paras[p]["sids"]) or \
                any(i not in aligned_t for p in t for i in trg.paras[p]["sids"]):
            b["ok"], b["why"] = False, "unaligned"
        beads.append(b)
    beads.sort(key=lambda b: b["s_range"])

    # crossing: target order must follow source order
    for i, b in enumerate(beads):
        prev_t = beads[i - 1]["t_range"][1] if i else -1
        next_t = beads[i + 1]["t_range"][0] if i + 1 < len(beads) else float("inf")
        if not (prev_t < b["t_range"][0] and b["t_range"][1] < next_t):
            if b["ok"]:
                b["ok"], b["why"] = False, "crossing"

    stats["paras_src"] += len(spos)
    stats["paras_trg"] += len(tpos)
    stats["paras_src_unlinked"] += len(spos) - sum(len(b["s"]) for b in beads)
    stats["paras_trg_unlinked"] += len(tpos) - sum(len(b["t"]) for b in beads)
    return beads


def speakers(doc, paras):
    seen = []
    for p in paras:
        g = doc.paras[p]["group"]
        if g not in seen:
            seen.append(g)
    return seen


def make_record(src, trg, beads, attrs, opts, seg_no):
    sdoc, tdoc = attrs.get("fromDoc", ""), attrs.get("toDoc", "")
    sl = opts.src_lang or lang_of(sdoc)
    tl = opts.trg_lang or lang_of(tdoc)
    sp = [p for b in beads for p in b["s"]]
    tp = [p for b in beads for p in b["t"]]
    links = [l for b in beads for l in b["links"]]
    s_ids = [i for p in sp for i in src.paras[p]["sids"]]
    t_ids = [i for p in tp for i in trg.paras[p]["sids"]]
    s_sents = [src.sents[i][0] for i in s_ids]
    t_sents = [trg.sents[i][0] for i in t_ids]
    sg, tg = speakers(src, sp), speakers(trg, tp)
    key = opts.group_key
    s_spk = [src.groups[g] if g is not None else None for g in sg]
    t_spk = [trg.groups[g] if g is not None else None for g in tg]
    same = (len(sg) == 1 and len(tg) == 1 and s_spk[0] is not None and
            t_spk[0] is not None and s_spk[0].get(key) == t_spk[0].get(key))
    return {
        "src_lang": sl, "trg_lang": tl, "src_doc": sdoc, "trg_doc": tdoc,
        "seg": seg_no,
        "chapter": src.paras[sp[0]]["chapter"],
        "align": "%d-%d" % (len(sp), len(tp)),
        "n_beads": len(beads),
        "src_paras": [src.paras[p]["id"] for p in sp],
        "trg_paras": [trg.paras[p]["id"] for p in tp],
        "src_para_lens": [len(src.paras[p]["sids"]) for p in sp],
        "trg_para_lens": [len(trg.paras[p]["sids"]) for p in tp],
        "src_group": s_spk, "trg_group": t_spk, "same_group": same,
        "links": [l[0] for l in links], "n_links": len(links),
        "src_ids": s_ids, "trg_ids": t_ids,
        "size": max(text_size(s_sents, sl), text_size(t_sents, tl)),
        "src_sents": s_sents, "trg_sents": t_sents,
        "src_text": "\n".join(s_sents), "trg_text": "\n".join(t_sents),
    }


def bead_turn(src, trg, b, key):
    """(src group, trg group) of a bead if both sides are one speaker turn of
    the same speaker, else None."""
    sg, tg = speakers(src, b["s"]), speakers(trg, b["t"])
    if len(sg) != 1 or len(tg) != 1 or sg[0] is None or tg[0] is None:
        return None
    if src.groups[sg[0]].get(key) != trg.groups[tg[0]].get(key):
        return None
    return (sg[0], tg[0])


def process_pair(attrs, links, opts, store):
    stats = Counter()
    sdoc, tdoc = attrs.get("fromDoc", ""), attrs.get("toDoc", "")
    try:
        src, trg = store.load(sdoc), store.load(tdoc)
    except (FileNotFoundError, KeyError) as e:
        return [], stats, "document not found: %s" % e
    except ET.ParseError as e:
        return [], stats, "cannot parse %s / %s: %s" % (sdoc, tdoc, e)
    except DocTooLarge as e:
        return [], stats, "document too large (--max-doc-sents): %s" % e

    beads = find_beads(src, trg, links, stats)
    sl = opts.src_lang or lang_of(sdoc)
    tl = opts.trg_lang or lang_of(tdoc)
    for b in beads:
        stats["beads"] += 1
        if b["ok"] and opts.max_paras and max(len(b["s"]), len(b["t"])) > opts.max_paras:
            b["ok"], b["why"] = False, "too_many_paras"
        if b["ok"]:
            b["size"] = max(
                text_size([src.sents[i][0] for p in b["s"] for i in src.paras[p]["sids"]], sl),
                text_size([trg.sents[i][0] for p in b["t"] for i in trg.paras[p]["sids"]], tl))
            if opts.max_size and b["size"] > opts.max_size:
                b["ok"], b["why"] = False, "too_long"
        if not b["ok"]:
            stats["dropped_" + b["why"]] += 1

    # group kept beads into segments
    groups = []
    cur, cur_turn, cur_size, last = [], None, 0, None
    for b in beads:
        if not b["ok"]:
            last = None
            continue
        if opts.unit == "group":
            turn = bead_turn(src, trg, b, opts.group_key)
        elif opts.unit == "doc":
            turn = ("doc", src.paras[b["s"][0]]["chapter"])
        else:
            turn = None
        adjacent = (last is not None and
                    b["s_range"][0] == last["s_range"][1] + 1 and
                    b["t_range"][0] == last["t_range"][1] + 1)
        join = (opts.unit != "paragraph" and cur and turn is not None and
                turn == cur_turn and adjacent and
                (not opts.max_size or cur_size + b["size"] <= opts.max_size))
        if join:
            cur.append(b)
            cur_size += b["size"]
        else:
            if cur:
                groups.append(cur)
            cur, cur_turn, cur_size = [b], turn, b["size"]
        last = b
    if cur:
        groups.append(cur)

    recs = []
    for g in groups:
        rec = make_record(src, trg, g, attrs, opts, len(recs) + 1)
        if rec["size"] < opts.min_size:
            stats["dropped_short"] += 1
            continue
        if opts.same_group and not rec["same_group"]:
            stats["dropped_group"] += 1
            continue
        recs.append(rec)
    return recs, stats, None


# ---------------------------------------------------------------------------
# output
# ---------------------------------------------------------------------------

def _clean(s):
    return s.replace("\t", " ").replace("\n", " ")


def _open_out(path):
    if not path or path == "-":
        return sys.stdout
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    if path.endswith(".gz"):
        return gzip.open(path, "wt", encoding="utf-8")
    return open(path, "w", encoding="utf-8")


class Writer(object):
    def __init__(self, opts):
        self.opts = opts
        self.fmt = opts.format
        if self.fmt == "moses":
            if not opts.output or opts.output == "-":
                sys.exit("--format moses needs --output PREFIX")
            self.files = None
        else:
            self.out = _open_out(opts.output)

    def write(self, rec):
        sep = self.opts.sent_sep
        src = sep.join(rec["src_sents"])
        trg = sep.join(rec["trg_sents"])
        if self.fmt == "jsonl":
            self.out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        elif self.fmt == "tsv":
            self.out.write("\t".join([_clean(src), _clean(trg), rec["src_doc"],
                                      rec["trg_doc"], " ".join(rec["links"])]) + "\n")
        else:
            if self.files is None:
                p = self.opts.output
                self.files = [_open_out("%s.%s" % (p, rec["src_lang"] or "src")),
                              _open_out("%s.%s" % (p, rec["trg_lang"] or "trg")),
                              _open_out("%s.ids" % p)]
            self.files[0].write(_clean(src) + "\n")
            self.files[1].write(_clean(trg) + "\n")
            self.files[2].write("\t".join([
                rec["src_doc"], rec["trg_doc"],
                " ".join(str(x) for x in rec["src_paras"]),
                " ".join(str(x) for x in rec["trg_paras"]),
                " ".join(rec["src_ids"]), " ".join(rec["trg_ids"])]) + "\n")

    def close(self):
        if self.fmt == "moses":
            for f in self.files or []:
                f.close()
        elif self.out is not sys.stdout:
            self.out.close()


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

_STORE = None


def _init_worker(dirs, zips, tags, max_doc_sents=0, detokenize=False):
    global _STORE
    _STORE = DocStore(dirs, zips, tags, max_doc_sents, detokenize)


def _work(item):
    attrs, links, opts = item
    return process_pair(attrs, links, opts, _STORE)


def _tags(value):
    return {t.strip().lower() for t in value.split(",") if t.strip()}


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Extract aligned paragraphs from OPUS corpora with paragraph "
                    "markup, keeping only paragraphs that are consistent with "
                    "the sentence alignment.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("alignment", nargs="+",
                   help="XCES Align file(s), e.g. de-en.xml.gz ('-' = stdin)")
    p.add_argument("-d", "--dir", action="append", default=[],
                   help="directory with the documents (paths as in fromDoc/toDoc, "
                        ".gz optional); may be repeated")
    p.add_argument("-z", "--zip", action="append", default=[],
                   help="zip file with the documents (e.g. OPUS raw/de.zip), "
                        "local or http(s) URL; may be repeated")
    p.add_argument("-o", "--output", default="-",
                   help="output file (jsonl/tsv, .gz ok) or prefix (moses)")
    p.add_argument("-f", "--format", choices=["jsonl", "tsv", "moses"], default="jsonl")
    p.add_argument("--sent-sep", default="\\n",
                   help="separator between sentences in tsv/moses output "
                        "(default: the two characters backslash + n)")
    p.add_argument("--detokenize", action="store_true",
                   help="detokenize the sentences with the Moses detokenizer "
                        "(sacremoses), for tokenized OPUS XML such as EUbookshop")
    p.add_argument("--src-lang", default=None, help="override source language")
    p.add_argument("--trg-lang", default=None, help="override target language")

    m = p.add_argument_group("markup")
    m.add_argument("--para-tag", default="P", help="paragraph element(s), comma-separated")
    m.add_argument("--group-tag", default="SPEAKER",
                   help="group element(s) (speaker turn, section, article), "
                        "comma-separated")
    m.add_argument("--chapter-tag", default="CHAPTER", help="chapter element(s)")
    m.add_argument("--group-key", default="ID",
                   help="attribute that identifies the same group in both "
                        "languages")
    m.add_argument("--para-from-id", default=None, metavar="REGEX",
                   help="paragraphs from sentence ids instead of paragraph "
                        "elements: consecutive sentences with the same group(1) "
                        "of REGEX form a paragraph (e.g. '^s?(\\d+)\\.')")
    m.add_argument("--group-from-id", default=None, metavar="REGEX",
                   help="groups from sentence ids instead of group elements "
                        "(group(1) of REGEX; the group key is then 'id')")

    g = p.add_argument_group("segments")
    g.add_argument("--unit", choices=["paragraph", "group", "speaker", "doc"],
                   default="paragraph",
                   help="paragraph: one segment per aligned paragraph group; "
                        "group (= speaker): join consecutive paragraph groups of "
                        "one group element (speaker turn, section) up to "
                        "--max-size; doc: join consecutive paragraph groups of "
                        "the document (within a chapter) up to --max-size")
    g.add_argument("--max-size", type=float, default=500,
                   help="maximum size in tokens (longer side); larger paragraph "
                        "groups are dropped (0 = no limit)")
    g.add_argument("--min-size", type=float, default=0,
                   help="drop segments below this size")
    g.add_argument("--max-paras", type=int, default=0,
                   help="drop paragraph groups with more paragraphs on one side "
                        "(1 = only 1:1 paragraph pairs, 0 = no limit)")
    g.add_argument("--same-group", "--same-speaker", dest="same_group",
                   action="store_true",
                   help="drop segments that do not belong to one group "
                        "(speaker turn) with the same key on both sides")
    g.add_argument("--min-doc-score", type=float, default=None,
                   help="skip document pairs whose linkGrp score is lower")
    g.add_argument("--unique-docs", action="store_true",
                   help="use every document only once: skip a linkGrp whose "
                        "fromDoc or toDoc was used before (e.g. Tanzil, where "
                        "every translation is aligned to every other one)")
    g.add_argument("--max-doc-sents", type=int, default=0,
                   help="skip documents with more sentences (0 = no limit)")
    g.add_argument("--max-docs", type=int, default=None,
                   help="only the first N linkGrps (document pairs) of each "
                        "alignment file, as fetch_docs.py --max-docs")
    p.add_argument("-j", "--jobs", type=int, default=1, help="parallel worker processes")
    opts = p.parse_args(argv)
    if opts.unit == "speaker":
        opts.unit = "group"
    if opts.group_from_id:
        opts.group_key = "id"
    if not opts.dir and not opts.zip:
        opts.dir = ["."]
    tags = (_tags(opts.para_tag), _tags(opts.group_tag), _tags(opts.chapter_tag),
            re.compile(opts.para_from_id) if opts.para_from_id else None,
            re.compile(opts.group_from_id) if opts.group_from_id else None)

    total = Counter()

    def items():
        ndocs = 0
        used_src, used_trg = set(), set()
        for path in opts.alignment:
            with open_any(path) as fh:
                for attrs, links in iter_linkgroups(fh):
                    ndocs += 1
                    if opts.max_docs and ndocs > opts.max_docs:
                        return
                    if opts.min_doc_score is not None and \
                            float(attrs.get("score", 1)) < opts.min_doc_score:
                        total["skipped_score"] += 1
                        continue
                    if not any(l[1] and l[2] for l in links):
                        total["skipped_empty"] += 1
                        continue
                    if opts.unique_docs:
                        sd, td = attrs.get("fromDoc"), attrs.get("toDoc")
                        if sd in used_src or td in used_trg:
                            total["skipped_used_doc"] += 1
                            continue
                        used_src.add(sd)
                        used_trg.add(td)
                    yield attrs, links, opts

    writer = Writer(opts)
    init = (opts.dir, opts.zip, tags, opts.max_doc_sents, opts.detokenize)
    if opts.jobs > 1:
        import multiprocessing as mp
        pool = mp.Pool(opts.jobs, initializer=_init_worker, initargs=init)
        results = pool.imap(_work, items(), chunksize=4)
    else:
        _init_worker(*init)
        results = (_work(it) for it in items())

    for recs, stats, err in results:
        if err:
            total["missing_docs" if "not found" in err else "skipped_docs"] += 1
            print("WARNING: " + err, file=sys.stderr)
            continue
        total["docs"] += 1
        total.update(stats)
        for rec in recs:
            writer.write(rec)
            total["segments"] += 1
            total["kept_beads"] += rec["n_beads"]
            total["align_" + rec["align"]] += 1
    writer.close()
    if opts.jobs > 1:
        pool.close()
        pool.join()
    keys = ["docs", "missing_docs", "skipped_docs", "segments", "beads",
            "kept_beads", "paras_src", "paras_trg", "paras_src_unlinked",
            "paras_trg_unlinked", "bad_ids"]
    keys += sorted(k for k in total if k.startswith("skipped_") and k not in keys)
    keys += sorted(k for k in total if k.startswith("dropped_"))
    keys += [k for k, _ in sorted(((k, v) for k, v in total.items()
                                   if k.startswith("align_")),
                                  key=lambda x: -x[1])[:12]]
    print("  ".join("%s: %d" % (k, total[k]) for k in keys), file=sys.stderr)


if __name__ == "__main__":
    main()
