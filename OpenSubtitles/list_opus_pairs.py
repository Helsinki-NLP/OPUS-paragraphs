#!/usr/bin/env python3
"""
list_opus_pairs.py -- list the language pairs (sentence alignment files) of an
OPUS corpus release on object storage, e.g.

  list_opus_pairs.py https://object.pouta.csc.fi/OPUS-OpenSubtitles/v2024

Prints one pair per line with the alignment file size in MB.
"""

import re
import sys
import urllib.request


def main():
    try:
        _main()
    except BrokenPipeError:
        pass


def _main():
    url = sys.argv[1].rstrip("/")
    base, release = url.rsplit("/", 1)
    host, bucket = base.rsplit("/", 1)
    marker = ""
    while True:
        q = "%s/%s?prefix=%s/xml/&max-keys=1000&marker=%s" % (host, bucket, release, marker)
        text = urllib.request.urlopen(q).read().decode("utf-8")
        entries = re.findall(r"<Key>([^<]*)</Key>.*?<Size>(\d+)</Size>", text)
        for key, size in entries:
            m = re.search(r"/xml/([^/]+-[^/]+)\.xml\.gz$", key)
            if m:
                print("%s\t%.1f" % (m.group(1), int(size) / 1e6))
        if "<IsTruncated>true" not in text or not entries:
            break
        marker = entries[-1][0]


if __name__ == "__main__":
    main()
