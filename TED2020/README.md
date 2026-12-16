# TED2020: aligned paragraphs from OPUS TED2020

Paragraph-level (document-level) parallel data from [OPUS TED2020](https://opus.nlpl.eu/TED2020/corpus/version/TED2020) v1: 108 languages, 4,796 language pairs (zips 0-23 MB per language). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd TED2020
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=de-en all          # one language pair (OPUS order)
make all                          # all language pairs
make UNIT=paragraph LANGPAIRS=de-en all  # another segment unit
make FETCH=docs MAX_DOCS=500 LANGPAIRS=de-en all   # sample: documents of the first 500 document pairs only
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/TED2020-chunks
```

* Default unit: `UNIT=doc` (consecutive aligned paragraphs of a document, up to `MAX_SIZE` tokens). Output: `TED2020-chunks/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag none --group-tag none --chapter-tag none --para-from-id '^(\d+)'`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `raw/xx.zip` of `https://object.pouta.csc.fi/OPUS-TED2020/v1/`, downloaded to `work/v1/`. `FETCH=docs` reads only the documents a pair needs from the remote zips (HTTP range requests) instead of downloading whole zips; this pays off for few pairs or samples of the big corpora.
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

One document per talk (`ted2020-<id>.xml`). The TED2020 data are transcript *lines* (subtitle-like translation units) with the same line number in all languages; OPUS split them into sentences, giving sentence ids `<line>` or `<line>.<n>`, and lines with several sentences are wrapped in `<p id="p<line>">`:

```xml
<text>
 <s id="1">Ich besuche die Zukunft beruflich.</s>
 <p id="p2">
  <s id="2.1">Nicht nur eine Zukunft -- viele mögliche Zukunftsszenarien.</s>
  <s id="2.2">Ich bringe Ihnen heute Beweise solcher Zukunftsszenarien mit.</s>
 </p>
 <s id="3">Wie eine Archäologin der Zukunft.</s>
```

There are no real paragraphs. The pipeline takes every line as a "paragraph" (`--para-from-id '^(\d+)'`, the line number from the sentence id) and, with `UNIT=doc` (the default), joins consecutive aligned lines of a talk into segments of up to 500 tokens. A talk is usually 3 to 5 such segments.

## Results

de-en (UNIT=doc): 2,709 talks, 12,863 segments, median 469 tokens (26 lines per segment); only 5 lines were dropped (too long).

## Files

* `Makefile`: settings for TED2020, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
