# UNPC: aligned paragraphs from OPUS UNPC (United Nations Parallel Corpus)

Paragraph-level (document-level) parallel data from [OPUS UNPC](https://opus.nlpl.eu/UNPC/corpus/version/UNPC) v1.0: 6 languages (ar, en, es, fr, ru, zh), 15 language pairs (zips 1.1-2.2 GB per language, alignments 100-300 MB per pair). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd UNPC
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=en-es all          # one language pair (OPUS order)
make all                          # all language pairs
make UNIT=paragraph LANGPAIRS=en-es all  # another segment unit
make FETCH=docs MAX_DOCS=500 LANGPAIRS=en-es all   # sample: documents of the first 500 document pairs only
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/UNPC-chunks
```

* Default unit: `UNIT=doc` (consecutive aligned paragraphs of a document, up to `MAX_SIZE` tokens). Output: `UNPC-chunks/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag p --group-tag none --chapter-tag none`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `raw/xx.zip` of `https://object.pouta.csc.fi/OPUS-UNPC/v1.0/`, downloaded to `work/v1.0/`. `FETCH=docs` reads only the documents a pair needs from the remote zips (HTTP range requests) instead of downloading whole zips; this pays off for few pairs or samples of the big corpora.
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

United Nations documents 1990-2014, one TEI document per document symbol (`<year>/<symbol path>.xml`). The header has `<p>` elements without sentences (ignored); the body has paragraphs `<p id="...">` with sentences `<s id="<p>:<n>">`:

```xml
<TEI.2><teiHeader>...</teiHeader>
  <text><body>
      <p id="8">
        <s id="8:1" lang="en">The present report has been provided to ...</s>
        <s id="8:2" lang="en">The report is submitted to the Executive Board ...</s>
      </p>
```

Many paragraphs are headings and one-sentence items; `UNIT=doc` gives longer segments. The linkGrps have a document alignment `score`; `SEGMENT_OPTS=--min-doc-score X` skips low-scoring document pairs. The zips are large: `FETCH=docs MAX_DOCS=N` fetches only the documents of the first N document pairs (for a sample).

## Results

en-es, first 2,000 document pairs: 218,235 paragraph segments (90% 1:1), median 17 tokens, 69% single sentences; `UNIT=doc`: 38,422 segments, median 221 tokens.

## Files

* `Makefile`: settings for UNPC, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
