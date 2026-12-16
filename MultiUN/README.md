# MultiUN: aligned paragraphs from OPUS MultiUN

Paragraph-level (document-level) parallel data from [OPUS MultiUN](https://opus.nlpl.eu/MultiUN/corpus/version/MultiUN) v1: 7 languages (ar, de, en, es, fr, ru, zh), 21 language pairs (zips 0.6-1 GB, de 18 MB). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd MultiUN
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=de-en all          # one language pair (OPUS order)
make all                          # all language pairs
make UNIT=paragraph LANGPAIRS=de-en all  # another segment unit
make FETCH=docs MAX_DOCS=500 LANGPAIRS=de-en all   # sample: documents of the first 500 document pairs only
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/MultiUN-chunks
```

* Default unit: `UNIT=doc` (consecutive aligned paragraphs of a document, up to `MAX_SIZE` tokens). Output: `MultiUN-chunks/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag p --group-tag none --chapter-tag none`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `raw/xx.zip` of `https://object.pouta.csc.fi/OPUS-MultiUN/v1/`, downloaded to `work/v1/`. `FETCH=docs` reads only the documents a pair needs from the remote zips (HTTP range requests) instead of downloading whole zips; this pays off for few pairs or samples of the big corpora.
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

United Nations documents (resolutions, reports), one document per UN symbol and year (`<year>/<symbol>.xml`), with paragraphs `<p n="...">`:

```xml
<DOC lang="Other" n="NO051590" id="S/RES/1590(2005)" date="2005/03/24">
<text><body>
	<p n="4"><s id="4"> Der Sicherheitsrat, </s></p>
	<p n="5"><s id="5"> unter Hinweis auf seine Resolutionen ... </s></p>
```

Most paragraphs are one sentence (UN documents number every operative paragraph), so `UNIT=doc` gives longer segments. The German part is small (resolutions only); for de-xx pairs `FETCH=docs` fetches only the documents needed from the large zip of the other language.

## Results

de-en: 3,750 documents. Paragraph unit: 137,824 segments (99.8% 1:1), median 30 tokens, 90% single sentences. `UNIT=doc`: 16,787 segments, median 394 tokens.

## Files

* `Makefile`: settings for MultiUN, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
