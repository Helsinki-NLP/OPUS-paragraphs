#!/usr/bin/env python3
"""
fetch_docs.py -- fetch the documents referenced by OPUS sentence alignment
files from (remote) OPUS per-language zip files.

  fetch_docs.py xml/en-es.xml.gz --zip-url https://object.pouta.csc.fi/OPUS-UNPC/v1.0/raw \\
      -o work/v1.0/docs [--max-docs N]

For each language, the documents named in fromDoc / toDoc of the alignment
files are extracted from <zip-url>/<lang>.zip and written to
<out>/<fromDoc or toDoc> (gzipped, e.g. docs/en/2005/A_RES_60_1.xml.gz), so
that opus_paragraphs.py can read them with -d <out>.  Remote zip files are
read with HTTP range requests: only the central directory and the needed
members are transferred.  This is the way to go for corpora with very large
zip files (UNPC, MultiUN, EUbookshop) when only some language pairs or a
sample of documents is needed.  Local zip files work too (--zip-url can be a
directory).  Documents that are already there are skipped.

Requires only the Python standard library.
"""

import argparse
import gzip
import io
import os
import re
import struct
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed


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


def is_url(src):
    return src.startswith("http://") or src.startswith("https://")


def open_source(src, buffer_size=1 << 16):
    if is_url(src):
        return io.BufferedReader(HTTPRangeFile(src), buffer_size=buffer_size)
    return open(src, "rb")


def doc_key(path):
    """'en/2005/A_RES_60_1.xml' from a fromDoc/toDoc value or a zip member
    ('UNPC/raw/en/2005/A_RES_60_1.xml'); None for other members."""
    if path.endswith("/"):
        return None
    if path.endswith(".gz"):
        path = path[:-3]
    if not path.endswith(".xml"):
        return None
    return re.sub(r"^(?:.*?/)?(?:raw|xml)/", "", path)


def needed_docs(align_files, max_docs=None):
    docs = defaultdict(set)
    for path in align_files:
        n = 0
        opener = gzip.open if path.endswith(".gz") else open
        with opener(path, "rb") as fh:
            try:
                for _, elem in ET.iterparse(fh, events=("start",)):
                    if elem.tag == "linkGrp":
                        for att in ("fromDoc", "toDoc"):
                            key = doc_key(elem.get(att, ""))
                            if key:
                                docs[key.split("/")[0]].add(key)
                        n += 1
                        if max_docs and n >= max_docs:
                            break
                    elif elem.tag == "link":
                        elem.clear()
            except ET.ParseError:
                pass
    return docs


def plan_lang(lang, keys, opts):
    """Read the zip's central directory once; return the ZipInfo entries of
    the documents still missing in the output directory, in file order."""
    todo = [k for k in sorted(keys)
            if not os.path.exists(os.path.join(opts.out, k + ".gz"))]
    if not todo:
        return [], 0
    src = opts.zip_url.rstrip("/") + "/" + lang + ".zip"
    with open_source(src, 1 << 20) as f, zipfile.ZipFile(f) as z:
        index = {}
        for info in z.infolist():
            k = doc_key(info.filename)
            if k:
                index.setdefault(k, info)
    infos, missing = [], 0
    for k in todo:
        if k in index:
            infos.append((k, index[k]))
        else:
            missing += 1
            print("WARNING: %s not in %s" % (k, src), file=sys.stderr)
    infos.sort(key=lambda x: x[1].header_offset)
    return infos, missing


def fetch_members(lang, infos, opts):
    """Extract the given members (sorted by offset) without re-reading the
    central directory; neighbouring members are read in one request."""
    src = opts.zip_url.rstrip("/") + "/" + lang + ".zip"
    done = 0
    with open_source(src, 1 << 18) as f:
        for k, info in infos:
            f.seek(info.header_offset)
            fields = struct.unpack(zipfile.structFileHeader,
                                   f.read(zipfile.sizeFileHeader))
            f.seek(fields[zipfile._FH_FILENAME_LENGTH] +
                   fields[zipfile._FH_EXTRA_FIELD_LENGTH], 1)
            ext = zipfile.ZipExtFile(f, "r", info, None, close_fileobj=False)
            data = ext.read()
            if info.filename.endswith(".gz"):
                data = gzip.decompress(data)
            target = os.path.join(opts.out, k + ".gz")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            tmp = target + ".tmp"
            with gzip.open(tmp, "wb") as g:
                g.write(data)
            os.replace(tmp, target)
            done += 1
    return lang, done


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("alignment", nargs="+", help="XCES Align files")
    p.add_argument("--zip-url", required=True,
                   help="base URL or directory with <lang>.zip files")
    p.add_argument("-o", "--out", required=True, help="output directory")
    p.add_argument("--max-docs", type=int, default=None,
                   help="only the documents of the first N linkGrps per file")
    p.add_argument("-j", "--jobs", type=int, default=8,
                   help="parallel downloads")
    p.add_argument("--chunk", type=int, default=200,
                   help="documents per download task")
    opts = p.parse_args(argv)

    docs = needed_docs(opts.alignment, opts.max_docs)
    total = sum(len(v) for v in docs.values())
    print("%d documents in %d languages" % (total, len(docs)), file=sys.stderr)
    tasks = []
    for lang in sorted(docs):
        infos, missing = plan_lang(lang, docs[lang], opts)
        print("%s: %d to fetch, %d missing in zip" % (lang, len(infos), missing),
              file=sys.stderr)
        for i in range(0, len(infos), opts.chunk):
            tasks.append((lang, infos[i:i + opts.chunk]))
    done = 0
    with ProcessPoolExecutor(max_workers=opts.jobs) as ex:
        futs = [ex.submit(fetch_members, lang, chunk, opts) for lang, chunk in tasks]
        for fut in as_completed(futs):
            lang, n = fut.result()
            done += n
            print("\r%d documents fetched" % done, end="", file=sys.stderr)
    print("", file=sys.stderr)


if __name__ == "__main__":
    main()
