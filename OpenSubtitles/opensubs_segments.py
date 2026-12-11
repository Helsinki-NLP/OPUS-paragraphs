#!/usr/bin/env python3
"""
opensubs_segments.py -- extract paragraph-level aligned segments from
OPUS OpenSubtitles (XML with time stamps + XCES Align sentence alignments).

The sentence alignment defines atomic alignment units (links).  The tool groups
consecutive links of each movie/episode into larger segments and picks the
segment boundaries with dynamic programming:

  * a boundary between two links is attractive when there is a long pause in
    the subtitle timing on BOTH sides (time between the end of the last
    subtitle block before the boundary and the start of the next block);
  * a boundary that falls inside a subtitle block (e.g. "-Yes. -No.") is
    penalised, since the flow of a dialogue continues there;
  * a boundary where sentences are missing from the alignment (unaligned
    sentences) gets a bonus, so that holes in the text tend to fall between
    segments instead of inside them;
  * segment size (tokens, characters or links, measured on the longer side)
    must stay within --max-size and should not go below --min-size;
  * pauses of at least --hard-break seconds (scene changes) always break.

Everything is streamed: the alignment file is read one <linkGrp> (= one
document pair) at a time and only the two subtitle documents of that pair are
loaded.  Subtitle documents can be read from a directory tree (plain or .gz
files) or directly from the OPUS per-language zip files (also the
password-protected devtest zips).  With --jobs N document pairs are processed
in parallel, which is meant for the full OPUS OpenSubtitles training data.

Requires only the Python standard library (Python >= 3.8).
"""

import argparse
import gzip
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from bisect import bisect_right
from functools import lru_cache

# languages for which whitespace tokenisation is meaningless; for those the
# "tokens" size unit counts characters / CJK_CHARS_PER_TOKEN instead
NO_SPACE_LANGS = {"zh", "ja", "th", "lo", "km", "my", "bo", "dz"}
CJK_CHARS_PER_TOKEN = 1.5

TIME_RE = re.compile(r"(-?)(\d+):(\d+):(\d+)(?:[,.:](\d+))?")


def parse_time(value):
    """'00:01:02,345' -> 62.345 (seconds); None if unparsable."""
    if not value:
        return None
    m = TIME_RE.search(value)
    if not m:
        return None
    sign, h, mi, s, frac = m.groups()
    t = int(h) * 3600 + int(mi) * 60 + int(s)
    if frac:
        t += int(frac) / (10 ** len(frac))
    return -t if sign else t


def fmt_time(t):
    if t is None:
        return None
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


# ---------------------------------------------------------------------------
# subtitle documents
# ---------------------------------------------------------------------------

class Sentence(object):
    __slots__ = ("id", "text", "start", "end", "first_time", "last_time")

    def __init__(self, sid, text, start, end, first_time, last_time):
        self.id = sid
        self.text = text            # plain text (tokens joined by space)
        self.start = start          # block start time if the sentence starts a block
        self.end = end              # block end time if the sentence ends a block
        self.first_time = first_time  # earliest time stamp inside the sentence
        self.last_time = last_time    # latest time stamp inside the sentence


def read_sentences(fileobj):
    """Stream-parse an OPUS subtitle XML document (raw or tokenized).

    Returns (dict id -> Sentence, list of ids in document order).
    """
    sents = {}
    order = []
    # text before/after time stamps must be tracked in document order, so we
    # walk the finished <s> element recursively
    for event, elem in ET.iterparse(fileobj, events=("end",)):
        if elem.tag != "s":
            continue
        sid = elem.get("id")
        events = []   # sequence of ('t', id, value) and ('x', text)
        words = []
        _walk(elem, events, words)
        if words:
            text = " ".join(words)
        else:
            text = " ".join("".join(e[1] for e in events if e[0] == "x").split())
        start = end = None
        first_time = last_time = None
        seen_text = False
        last_event_time = None
        for e in events:
            if e[0] == "x":
                if e[1].strip():
                    seen_text = True
                    last_event_time = None
            else:
                _, tid, tval = e
                t = parse_time(tval)
                if t is None:
                    continue
                if first_time is None:
                    first_time = t
                last_time = t
                if not seen_text and tid.endswith("S") and start is None:
                    start = t
                last_event_time = (tid, t)
        if last_event_time is not None and last_event_time[0].endswith("E"):
            end = last_event_time[1]
        sents[sid] = Sentence(sid, text, start, end, first_time, last_time)
        order.append(sid)
        elem.clear()
    return sents, order


def _walk(elem, events, words):
    if elem.text:
        events.append(("x", elem.text))
    for child in elem:
        if child.tag == "time":
            events.append(("t", child.get("id", ""), child.get("value")))
        elif child.tag == "w":
            w = "".join(child.itertext())
            if w:
                words.append(w)
            events.append(("x", w))
        else:
            _walk(child, events, words)
        if child.tail:
            events.append(("x", child.tail))


class DocStore(object):
    """Locate and open subtitle documents named in the alignment file.

    Sources are searched in order: directories (doc path relative to the dir,
    with or without .gz) and zip files (member whose path ends with the doc
    path, with or without .gz, e.g. OpenSubtitles/raw/de/2024/x/y.xml).
    """

    def __init__(self, dirs=(), zips=(), password=None):
        self.dirs = list(dirs)
        self.zip_paths = list(zips)
        self.password = password.encode("utf-8") if password else None
        self._zips = None
        self._index = None

    def _open_zips(self):
        if self._zips is not None:
            return
        self._zips = []
        self._index = {}
        for zi, path in enumerate(self.zip_paths):
            z = zipfile.ZipFile(path)
            self._zips.append(z)
            for name in z.namelist():
                key = _doc_key(name)
                if key:
                    self._index.setdefault(key, (zi, name))

    def open(self, doc):
        for d in self.dirs:
            for cand in _variants(doc):
                p = os.path.join(d, cand)
                if os.path.isfile(p):
                    return gzip.open(p, "rb") if p.endswith(".gz") else open(p, "rb")
        if self.zip_paths:
            self._open_zips()
            hit = self._index.get(_doc_key(doc))
            if hit:
                zi, name = hit
                f = self._zips[zi].open(name, pwd=self.password)
                return gzip.GzipFile(fileobj=f) if name.endswith(".gz") else f
        raise FileNotFoundError(doc)

    @lru_cache(maxsize=8)
    def load(self, doc):
        with self.open(doc) as f:
            return read_sentences(f)


def _variants(doc):
    if doc.endswith(".gz"):
        return [doc, doc[:-3]]
    return [doc, doc + ".gz"]


def _doc_key(path):
    """Normalise a doc path to 'lang/year/movie/file.xml' (last 4 parts)."""
    if path.endswith("/"):
        return None
    if path.endswith(".gz"):
        path = path[:-3]
    if not path.endswith(".xml"):
        return None
    parts = path.split("/")
    return "/".join(parts[-4:])


# ---------------------------------------------------------------------------
# alignment
# ---------------------------------------------------------------------------

def iter_linkgroups(fileobj):
    """Yield (attrs, [(link_id, [src ids], [trg ids], attrs), ...]) per linkGrp."""
    links = []
    in_group = False
    try:
        for event, elem in ET.iterparse(fileobj, events=("start", "end")):
            if event == "start":
                if elem.tag == "linkGrp":
                    links = []
                    in_group = True
                continue
            if elem.tag == "link":
                xt = elem.get("xtargets", ";")
                s, _, t = xt.partition(";")
                links.append((elem.get("id"), s.split(), t.split(), dict(elem.attrib)))
                elem.clear()
            elif elem.tag == "linkGrp":
                in_group = False
                yield dict(elem.attrib), links
                elem.clear()
    except ET.ParseError:
        # the devtest alignment files lack the closing </cesAlign>: accept a
        # truncated file as long as we are not in the middle of a linkGrp
        if in_group:
            raise


def open_any(path):
    if path == "-":
        return sys.stdin.buffer
    if path.endswith(".gz"):
        return gzip.open(path, "rb")
    return open(path, "rb")


# ---------------------------------------------------------------------------
# segmentation
# ---------------------------------------------------------------------------

def text_size(text, lang, unit):
    if unit == "chars":
        return len(text)
    base = (lang or "").split("_")[0].split("-")[0].lower()
    if base in NO_SPACE_LANGS:
        return len("".join(text.split())) / CJK_CHARS_PER_TOKEN
    return len(text.split())


def side_gap(sents, order_pos, order, prev_ids, next_ids):
    """Pause between the last sentence of prev_ids and the first of next_ids.

    Returns (gap, holes): gap is None when the boundary lies inside a subtitle
    block (or no timing information), holes = number of sentences of the
    document between the two that are not part of any link here.
    """
    a = sents.get(prev_ids[-1])
    b = sents.get(next_ids[0])
    if a is None or b is None:
        return None, 0
    holes = max(0, order_pos[b.id] - order_pos[a.id] - 1)
    if holes:
        # skipped (unaligned) sentences in between: use the latest time
        # stamp before and the earliest after as an approximation
        ta = a.end if a.end is not None else a.last_time
        tb = b.start if b.start is not None else b.first_time
        if ta is None or tb is None:
            return None, holes
        return max(0.0, tb - ta), holes
    if a.end is None or b.start is None:
        return None, 0
    return max(0.0, b.start - a.end), 0


def boundary_features(links, src, trg):
    """Per boundary between link k and k+1: (gap, inside_block, holes)."""
    ssents, sorder = src
    tsents, torder = trg
    spos = {sid: i for i, sid in enumerate(sorder)}
    tpos = {sid: i for i, sid in enumerate(torder)}
    feats = []
    last_s = last_t = None
    # precompute next non-empty side from each position
    n = len(links)
    next_s = [None] * (n + 1)
    next_t = [None] * (n + 1)
    for k in range(n - 1, -1, -1):
        next_s[k] = links[k][1] if links[k][1] else next_s[k + 1]
        next_t[k] = links[k][2] if links[k][2] else next_t[k + 1]
    for k in range(n - 1):
        if links[k][1]:
            last_s = links[k][1]
        if links[k][2]:
            last_t = links[k][2]
        gaps = []
        inside = False
        holes = 0
        for last, nxt, sents, pos in ((last_s, next_s[k + 1], ssents, spos),
                                      (last_t, next_t[k + 1], tsents, tpos)):
            if not last or not nxt:
                continue
            g, h = side_gap(sents, pos, None, last, nxt)
            holes += h
            if g is None:
                inside = True
            else:
                gaps.append(g)
        gap = min(gaps) if gaps and not inside else (0.0 if inside else None)
        feats.append((gap, inside, holes))
    return feats


def doc_min_gap(feats, opts):
    """Break-even pause for one document: a fixed value, or (with
    --min-gap auto) the --gap-percentile of all timed boundary gaps of the
    document, but at least --min-gap-floor.  Subtitle files differ a lot in
    how long text stays on screen, so a per-file threshold adapts to that."""
    if opts.min_gap != "auto":
        return float(opts.min_gap)
    gaps = sorted(f[0] for f in feats if not f[1] and f[0] is not None)
    if not gaps:
        return opts.min_gap_floor
    k = min(len(gaps) - 1, int(len(gaps) * opts.gap_percentile / 100.0))
    return max(opts.min_gap_floor, gaps[k])


def segment(sizes, feats, opts, min_gap=None):
    """Dynamic programming over link boundaries.

    sizes[k]: size of link k; feats[k]: features of boundary after link k.
    Returns list of (start, end) link index ranges (end exclusive).
    """
    n = len(sizes)
    if n == 0:
        return []
    if min_gap is None:
        min_gap = doc_min_gap(feats, opts)
    prefix = [0.0]
    for s in sizes:
        prefix.append(prefix[-1] + s)

    def bscore(k):  # score for breaking after link k
        gap, inside, holes = feats[k]
        if inside:
            sc = -opts.inside_penalty
        elif gap is None:
            sc = -min_gap
        else:
            sc = min(gap, opts.gap_cap) - min_gap
        if holes:
            sc += opts.hole_bonus
        return sc

    def hard(k):
        g = feats[k][0]
        return opts.hard_break is not None and g is not None and \
            not feats[k][1] and g >= opts.hard_break

    NEG = float("-inf")
    best = [NEG] * (n + 1)
    back = [0] * (n + 1)
    best[0] = 0.0
    for j in range(1, n + 1):
        i = j - 1
        while i >= 0:
            size = prefix[j] - prefix[i]
            if size > opts.max_size and j - i > 1:
                break
            if best[i] > NEG:
                sc = best[i]
                if size < opts.min_size:
                    sc -= opts.small_penalty * (opts.min_size - size) / max(opts.min_size, 1)
                if j < n:
                    sc += bscore(j - 1)
                if sc > best[j]:
                    best[j] = sc
                    back[j] = i
            # cannot extend a segment across a hard break
            if i > 0 and hard(i - 1):
                break
            i -= 1
    segs = []
    j = n
    while j > 0:
        i = back[j]
        segs.append((i, j))
        j = i
    segs.reverse()
    return segs


# ---------------------------------------------------------------------------
# processing a document pair
# ---------------------------------------------------------------------------

def fill_unaligned(seg_ids, sents, order, mode):
    """Add sentences of one side that are not part of any link.

    seg_ids: per segment, the aligned sentence ids of this side.
    mode 'inside': add unaligned sentences lying between the first and last
    aligned sentence of a segment.  mode 'all': additionally attach those
    between segments (and before the first / after the last segment) to the
    neighbouring segment that is closer in time (earlier one on ties or
    without timing).  Returns (ids per segment in document order,
    unaligned ids per segment).
    """
    pos = {sid: k for k, sid in enumerate(order)}
    spans = []
    for ids in seg_ids:
        p = [pos[i] for i in ids if i in pos]
        spans.append((min(p), max(p)) if p else None)
    extra = [set() for _ in seg_ids]
    used = set(pos[i] for ids in seg_ids for i in ids if i in pos)
    for k, sp in enumerate(spans):
        if sp:
            for q in range(sp[0], sp[1] + 1):
                if q not in used:
                    extra[k].add(q)
    if mode == "all":
        idx = [k for k, sp in enumerate(spans) if sp]
        if idx:
            taken = used.union(*extra)
            for q in range(len(order)):
                if q in taken:
                    continue
                prev = [k for k in idx if spans[k][1] < q]
                nxt = [k for k in idx if spans[k][0] > q]
                kp = prev[-1] if prev else None
                kn = nxt[0] if nxt else None
                if kp is None or kn is None:
                    extra[kp if kn is None else kn].add(q)
                    continue
                s = sents[order[q]]
                a = sents[order[spans[kp][1]]]
                b = sents[order[spans[kn][0]]]
                ta = a.end if a.end is not None else a.last_time
                tb = b.start if b.start is not None else b.first_time
                if None in (ta, tb, s.first_time, s.last_time) or \
                        s.first_time - ta <= tb - s.last_time:
                    extra[kp].add(q)
                else:
                    extra[kn].add(q)
    full, unal = [], []
    for k, ids in enumerate(seg_ids):
        ps = sorted(set(pos[i] for i in ids if i in pos) | extra[k])
        full.append([order[q] for q in ps])
        unal.append([order[q] for q in sorted(extra[k])])
    return full, unal


def lang_of(doc):
    return doc.split("/")[0] if "/" in doc else None


def process_pair(args):
    attrs, links, opts, store = args
    from_doc, to_doc = attrs.get("fromDoc"), attrs.get("toDoc")
    try:
        src = store.load(from_doc)
        trg = store.load(to_doc)
    except (FileNotFoundError, KeyError) as e:
        return [], "missing document %s" % e
    except (ET.ParseError, zipfile.BadZipFile, OSError, RuntimeError) as e:
        return [], "cannot read %s / %s: %s" % (from_doc, to_doc, e)

    slang = opts.src_lang or lang_of(from_doc)
    tlang = opts.trg_lang or lang_of(to_doc)
    if not opts.keep_empty:
        links = [l for l in links if l[1] and l[2]]
    ssents, tsents = src[0], trg[0]
    sizes = []
    for _, sids, tids, _a in links:
        stext = " ".join(ssents[i].text for i in sids if i in ssents)
        ttext = " ".join(tsents[i].text for i in tids if i in tsents)
        if opts.size_unit == "links":
            sizes.append(1)
        else:
            sizes.append(max(text_size(stext, slang, opts.size_unit),
                             text_size(ttext, tlang, opts.size_unit)))
    feats = boundary_features(links, src, trg)
    min_gap = doc_min_gap(feats, opts)
    segs = segment(sizes, feats, opts, min_gap)

    seg_s = [[s for l in links[i:j] for s in l[1]] for i, j in segs]
    seg_t = [[t for l in links[i:j] for t in l[2]] for i, j in segs]
    if opts.unaligned != "drop":
        seg_s, un_s = fill_unaligned(seg_s, ssents, src[1], opts.unaligned)
        seg_t, un_t = fill_unaligned(seg_t, tsents, trg[1], opts.unaligned)
    out = []
    for n, (i, j) in enumerate(segs):
        sids, tids = seg_s[n], seg_t[n]
        s_list = [ssents[s].text for s in sids if s in ssents]
        t_list = [tsents[t].text for t in tids if t in tsents]
        times = [x for s in sids if s in ssents
                 for x in (ssents[s].first_time, ssents[s].last_time) if x is not None]
        internal = feats[i:j - 1]
        rec = {
            "src_lang": slang,
            "trg_lang": tlang,
            "src_doc": from_doc,
            "trg_doc": to_doc,
            "seg": n,
            "links": [l[0] for l in links[i:j]],
            "src_ids": sids,
            "trg_ids": tids,
            "start": fmt_time(min(times)) if times else None,
            "end": fmt_time(max(times)) if times else None,
            "size": round(sum(sizes[i:j]), 1),
            "n_links": j - i,
            "gap_before": None if i == 0 or feats[i - 1][0] is None else round(feats[i - 1][0], 3),
            "gap_after": None if j >= len(links) or feats[j - 1][0] is None else round(feats[j - 1][0], 3),
            "max_internal_gap": max([f[0] for f in internal if f[0] is not None], default=None),
            "holes": sum(f[2] for f in internal),
            "src_sents": s_list,
            "trg_sents": t_list,
            "src_text": "\n".join(s_list),
            "trg_text": "\n".join(t_list),
        }
        rec["min_gap"] = round(min_gap, 3)
        if opts.unaligned != "drop":
            rec["src_unaligned"] = un_s[n]
            rec["trg_unaligned"] = un_t[n]
        if "score" in attrs:
            rec["doc_score"] = attrs["score"]
        out.append(rec)
    return out, None


# ---------------------------------------------------------------------------
# output
# ---------------------------------------------------------------------------

class Writer(object):
    def __init__(self, opts):
        self.opts = opts
        self.fmt = opts.format
        if self.fmt == "jsonl":
            self.out = _open_out(opts.output)
        elif self.fmt == "tsv":
            self.out = _open_out(opts.output)
        else:  # moses: <prefix>.<src>, <prefix>.<trg>, <prefix>.ids
            if not opts.output or opts.output == "-":
                sys.exit("--format moses needs --output PREFIX")
            self.prefix = opts.output
            self.files = None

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
                sl = self.opts.src_lang or lang_of(rec["src_doc"]) or "src"
                tl = self.opts.trg_lang or lang_of(rec["trg_doc"]) or "trg"
                self.files = [_open_out("%s.%s" % (self.prefix, sl)),
                              _open_out("%s.%s" % (self.prefix, tl)),
                              _open_out("%s.ids" % self.prefix)]
            self.files[0].write(_clean(src) + "\n")
            self.files[1].write(_clean(trg) + "\n")
            self.files[2].write("\t".join([rec["src_doc"], rec["trg_doc"],
                                           " ".join(rec["src_ids"]),
                                           " ".join(rec["trg_ids"]),
                                           rec["start"] or "", rec["end"] or ""]) + "\n")

    def close(self):
        if self.fmt == "moses":
            for f in self.files or []:
                f.close()
        elif self.out is not sys.stdout:
            self.out.close()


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


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

_STORE = None


def _init_worker(dirs, zips, password):
    global _STORE
    _STORE = DocStore(dirs, zips, password)


def _work(item):
    attrs, links, opts = item
    return process_pair((attrs, links, opts, _STORE))


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Extract paragraph-level aligned segments from OPUS "
                    "OpenSubtitles using subtitle timing to find breaks.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("alignment", nargs="+",
                   help="XCES Align file(s), e.g. test/de-en.xml.gz ('-' = stdin)")
    p.add_argument("-d", "--dir", action="append", default=[],
                   help="directory with subtitle XML (paths as in fromDoc/toDoc, "
                        ".gz optional); may be repeated")
    p.add_argument("-z", "--zip", action="append", default=[],
                   help="zip file with subtitle XML (e.g. OPUS de.zip); may be repeated")
    p.add_argument("--password-file", default=None,
                   help="file with the password for encrypted zip files; "
                        "alternatively set the environment variable "
                        "OPUS_ZIP_PASSWORD (never pass passwords as arguments)")
    p.add_argument("-o", "--output", default="-",
                   help="output file (jsonl/tsv, .gz ok) or prefix (moses)")
    p.add_argument("-f", "--format", choices=["jsonl", "tsv", "moses"], default="jsonl")
    p.add_argument("--sent-sep", default="\\n",
                   help="separator between sentences of a segment in tsv/moses "
                        "output (default: the two characters backslash + n)")
    p.add_argument("--src-lang", default=None, help="override source language")
    p.add_argument("--trg-lang", default=None, help="override target language")

    g = p.add_argument_group("segmentation")
    g.add_argument("--size-unit", choices=["tokens", "chars", "links"], default="tokens",
                   help="how segment size is measured (on the longer side)")
    g.add_argument("--min-size", type=float, default=40,
                   help="preferred minimum segment size (soft)")
    g.add_argument("--max-size", type=float, default=500,
                   help="maximum segment size (hard, except single long links)")
    g.add_argument("--min-gap", default="auto",
                   help="pause (seconds) above which breaking is preferred over "
                        "continuing, or 'auto' = per-document --gap-percentile")
    g.add_argument("--gap-percentile", type=float, default=75,
                   help="percentile of a document's pauses used by --min-gap auto")
    g.add_argument("--min-gap-floor", type=float, default=1.0,
                   help="lower bound (seconds) for the automatic --min-gap")
    g.add_argument("--gap-cap", type=float, default=10.0,
                   help="pauses longer than this count as this long")
    g.add_argument("--hard-break", type=float, default=30.0,
                   help="always break at pauses of at least this many seconds "
                        "(<=0 disables)")
    g.add_argument("--inside-penalty", type=float, default=4.0,
                   help="penalty for breaking inside a subtitle block")
    g.add_argument("--hole-bonus", type=float, default=2.0,
                   help="bonus for breaking where unaligned sentences are skipped")
    g.add_argument("--small-penalty", type=float, default=20.0,
                   help="penalty for a segment below --min-size (scaled by shortfall)")
    g.add_argument("--unaligned", choices=["drop", "inside", "all"], default="drop",
                   help="sentences not covered by any link: drop them, keep those "
                        "inside a segment's span, or keep all (sentences between "
                        "segments go to the segment closer in time)")
    g.add_argument("--keep-empty", action="store_true",
                   help="keep 1:0 / 0:1 links (default: drop them)")

    f = p.add_argument_group("filtering")
    f.add_argument("--min-doc-score", type=float, default=None,
                   help="skip document pairs whose linkGrp score is lower")
    f.add_argument("--skip-holes", action="store_true",
                   help="drop segments that contain unaligned (skipped) sentences")
    f.add_argument("--drop-short", type=float, default=0,
                   help="drop segments smaller than this size")
    f.add_argument("--max-docs", type=int, default=None, help="stop after N document pairs")
    p.add_argument("-j", "--jobs", type=int, default=1,
                   help="parallel worker processes (for large training data)")
    p.add_argument("-v", "--verbose", action="store_true")
    opts = p.parse_args(argv)
    if opts.hard_break is not None and opts.hard_break <= 0:
        opts.hard_break = None
    if not opts.dir and not opts.zip:
        opts.dir = ["."]
    if opts.password_file:
        with open(opts.password_file, encoding="utf-8") as f:
            opts.password = f.read().strip()
    else:
        opts.password = os.environ.get("OPUS_ZIP_PASSWORD")

    def items():
        ndocs = 0
        for path in opts.alignment:
            with open_any(path) as fh:
                for attrs, links in iter_linkgroups(fh):
                    if opts.min_doc_score is not None and \
                            float(attrs.get("score", 1)) < opts.min_doc_score:
                        continue
                    yield attrs, links, opts
                    ndocs += 1
                    if opts.max_docs and ndocs >= opts.max_docs:
                        return

    writer = Writer(opts)
    stats = {"docs": 0, "segments": 0, "links": 0, "missing": 0, "dropped": 0}
    if opts.jobs > 1:
        import multiprocessing as mp
        pool = mp.Pool(opts.jobs, initializer=_init_worker,
                       initargs=(opts.dir, opts.zip, opts.password))
        results = pool.imap(_work, items(), chunksize=4)
    else:
        _init_worker(opts.dir, opts.zip, opts.password)
        results = (_work(it) for it in items())

    for recs, err in results:
        if err:
            stats["missing"] += 1
            print("WARNING: " + err, file=sys.stderr)
            continue
        stats["docs"] += 1
        for rec in recs:
            if (opts.skip_holes and rec["holes"]) or rec["size"] < opts.drop_short:
                stats["dropped"] += 1
                continue
            writer.write(rec)
            stats["segments"] += 1
            stats["links"] += rec["n_links"]
    writer.close()
    if opts.jobs > 1:
        pool.close()
        pool.join()
    print("docs: %(docs)d  segments: %(segments)d  links: %(links)d  "
          "dropped: %(dropped)d  missing docs: %(missing)d" % stats, file=sys.stderr)


if __name__ == "__main__":
    main()
