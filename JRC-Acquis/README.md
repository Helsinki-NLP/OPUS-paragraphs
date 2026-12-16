# JRC-Acquis: aligned paragraphs from OPUS JRC-Acquis

Paragraph-level (document-level) parallel data from [OPUS JRC-Acquis](https://opus.nlpl.eu/JRC-Acquis/corpus/version/JRC-Acquis) v3.0: 22 languages, 231 language pairs (zips 50-150 MB per language). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd JRC-Acquis
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=de-en all          # one language pair (OPUS order)
make all                          # all language pairs
make UNIT=paragraph LANGPAIRS=de-en all  # another segment unit
make FETCH=docs MAX_DOCS=500 LANGPAIRS=de-en all   # sample: documents of the first 500 document pairs only
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/JRC-Acquis-chunks
```

* Default unit: `UNIT=doc` (consecutive aligned paragraphs of a document, up to `MAX_SIZE` tokens). Output: `JRC-Acquis-chunks/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag p,head --group-tag none --chapter-tag div`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `raw/xx.zip` of `https://object.pouta.csc.fi/OPUS-JRC-Acquis/v3.0/`, downloaded to `work/v3.0/`. `FETCH=docs` reads only the documents a pair needs from the remote zips (HTTP range requests) instead of downloading whole zips; this pays off for few pairs or samples of the big corpora.
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

EU legislation (Acquis Communautaire), one TEI document per CELEX number (`jrc<celex>-<lang>.xml`). The text has a `<head>` and `<div type="body">` / annexes with numbered paragraphs `<p n="...">` (the paragraph id is the `n` attribute):

```xml
<TEI.2 n="32002R1342" lang="de" id="jrc32002R1342-de">
  <teiHeader>...</teiHeader>
  <text><body>
      <head n="1">Verordnung (EG) Nr. 1342/2002 der Kommission ...</head>
      <div type="body">
        <p n="2"><s id="2">Verordnung (EG) Nr. 1342/2002 der Kommission</s></p>
        <p n="9"><s id="9.0">(1) Zur Lösung ...</s><s id="9.1">...</s></p>
```

Paragraphs are `<p>` and `<head>`; the `<div>` type is the chapter, so `UNIT=doc` does not join body text and annexes. Most JRC paragraphs are one sentence (numbered articles, recitals, list items), so `UNIT=doc` gives the more useful segments. The text is as in the JRC release, which is partly pre-tokenized (`Nr .`, `Zoll - und`).

## Results

de-en: 12,035 document pairs. Paragraph unit: 621,883 segments (98% 1:1), median 17 tokens, 86% single sentences. `UNIT=doc`: 39,455 segments, median 456 tokens. Only about 30% of the sentences in the documents are covered by links (the OPUS alignment of many JRC documents covers only part of them, or a different version of the document), so many paragraphs are dropped as unaligned.

## Files

* `Makefile`: settings for JRC-Acquis, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
