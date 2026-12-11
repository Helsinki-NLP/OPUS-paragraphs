#!/usr/bin/env python3
"""
fetch_docs.py -- fetch the subtitle documents referenced by XCES alignment
files from (remote) OPUS zip archives.

For each language, the documents named in fromDoc / toDoc of the given
alignment files are extracted from <zip-url>/<lang>.zip and written to
<out>/<lang>/<year>/<movie>/<file>.xml.gz.  Remote zip files are read with
HTTP range requests, so only the central directory and the needed members
are transferred (the devtest zips contain many more files than the test
sets need).  Local zip files work too (--zip-url can be a directory).

The zip password is read from --password-file or from the environment
variable named by --password-env (default OPUS_ZIP_PASSWORD), never from
the command line.

Requires only the Python standard library.
"""

import argparse
import gzip
import io
import os
import struct
import sys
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
        with urllib.request.urlopen(req) as r:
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
                with urllib.request.urlopen(req, timeout=120) as r:
                    data = r.read()
                break
            except OSError:
                if attempt == self.retries - 1:
                    raise
        data = data[:n]
        b[:len(data)] = data
        self.pos += len(data)
        return len(data)


def open_zip(src):
    if src.startswith("http://") or src.startswith("https://"):
        raw = HTTPRangeFile(src)
        return zipfile.ZipFile(io.BufferedReader(raw, buffer_size=1 << 20))
    return zipfile.ZipFile(src)


def doc_key(path):
    """'lang/year/movie/file.xml' from any doc or zip member path."""
    if path.endswith(".gz"):
        path = path[:-3]
    if not path.endswith(".xml"):
        return None
    return "/".join(path.split("/")[-4:])


def needed_docs(align_files):
    docs = defaultdict(set)
    for path in align_files:
        opener = gzip.open if path.endswith(".gz") else open
        with opener(path, "rb") as fh:
            try:
                for _, elem in ET.iterparse(fh, events=("start",)):
                    if elem.tag == "linkGrp":
                        for att in ("fromDoc", "toDoc"):
                            key = doc_key(elem.get(att, ""))
                            if key:
                                docs[key.split("/")[0]].add(key)
            except ET.ParseError:
                pass  # devtest alignment files lack </cesAlign>
    return docs


def read_password(opts):
    if opts.password_file:
        with open(opts.password_file, encoding="utf-8") as f:
            return f.read().strip().encode("utf-8")
    pw = os.environ.get(opts.password_env)
    return pw.encode("utf-8") if pw else None


def zip_source(opts, lang):
    base = opts.zip_url.rstrip("/")
    return base + "/" + lang + ".zip"


def open_source(src):
    if src.startswith("http://") or src.startswith("https://"):
        return io.BufferedReader(HTTPRangeFile(src), buffer_size=1 << 18)
    return open(src, "rb")


def plan_lang(lang, keys, opts):
    """Read the zip's central directory once and return the ZipInfo entries
    of the documents still missing in the output directory."""
    todo = [k for k in sorted(keys)
            if not os.path.exists(os.path.join(opts.out, k + ".gz"))]
    if not todo:
        return [], 0
    src = zip_source(opts, lang)
    with open_zip(src) as z:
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
    infos.sort(key=lambda x: x[1].header_offset)   # sequential reads
    return infos, missing


def fetch_members(lang, infos, opts, password):
    """Extract the given members without re-reading the central directory."""
    src = zip_source(opts, lang)
    done = 0
    with open_source(src) as f:
        for k, info in infos:
            f.seek(info.header_offset)
            header = f.read(zipfile.sizeFileHeader)
            fields = struct.unpack(zipfile.structFileHeader, header)
            f.seek(fields[zipfile._FH_FILENAME_LENGTH] +
                   fields[zipfile._FH_EXTRA_FIELD_LENGTH], 1)
            pwd = password if info.flag_bits & 0x1 else None   # only if encrypted
            ext = zipfile.ZipExtFile(f, "r", info, pwd, close_fileobj=False)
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
    p.add_argument("--password-file", default=None)
    p.add_argument("--password-env", default="OPUS_ZIP_PASSWORD")
    p.add_argument("-j", "--jobs", type=int, default=8,
                   help="parallel worker processes")
    p.add_argument("--chunk", type=int, default=500,
                   help="documents per extraction task")
    opts = p.parse_args(argv)

    password = read_password(opts)
    docs = needed_docs(opts.alignment)
    print("%d languages, %d documents" % (len(docs), sum(map(len, docs.values()))),
          file=sys.stderr)
    failed = 0
    # processes, not threads: zip decryption is pure Python and CPU-bound
    with ProcessPoolExecutor(opts.jobs) as ex:
        # read each central directory once (in parallel), then extract the
        # members in chunks so that big languages are processed in parallel
        plans = {l: ex.submit(plan_lang, l, k, opts) for l, k in docs.items()}
        tasks = []
        for l, fut in plans.items():
            try:
                infos, missing = fut.result()
            except Exception as e:  # noqa
                failed += 1
                print("ERROR: %s: %s" % (l, e), file=sys.stderr)
                continue
            failed += missing
            for i in range(0, len(infos), opts.chunk):
                tasks.append((l, infos[i:i + opts.chunk]))
        tasks.sort(key=lambda x: -len(x[1]))
        futs = [ex.submit(fetch_members, l, i, opts, password) for l, i in tasks]
        fetched = {}
        for fut in as_completed(futs):
            try:
                lang, done = fut.result()
                fetched[lang] = fetched.get(lang, 0) + done
            except Exception as e:  # noqa
                failed += 1
                print("ERROR: %s" % e, file=sys.stderr)
    for lang in sorted(docs):
        print("%s: fetched %d" % (lang, fetched.get(lang, 0)), file=sys.stderr)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
