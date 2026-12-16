# GlobalVoices: aligned paragraphs from OPUS GlobalVoices

Paragraph-level (document-level) parallel data from [OPUS GlobalVoices](https://opus.nlpl.eu/GlobalVoices/corpus/version/GlobalVoices) v2018q4: 48 languages, 854 language pairs (zips up to 115 MB). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd GlobalVoices
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=de-en all          # one language pair (OPUS order)
make all                          # all language pairs
make UNIT=doc LANGPAIRS=de-en all  # another segment unit
make FETCH=docs MAX_DOCS=500 LANGPAIRS=de-en all   # sample: documents of the first 500 document pairs only
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/GlobalVoices-paragraphs
```

* Default unit: `UNIT=paragraph` (one segment per aligned paragraph group). Output: `GlobalVoices-paragraphs/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag P,TITLE --group-tag none --chapter-tag none`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `raw/xx.zip` of `https://object.pouta.csc.fi/OPUS-GlobalVoices/v2018q4/`, downloaded to `work/v2018q4/`. `FETCH=docs` reads only the documents a pair needs from the remote zips (HTTP range requests) instead of downloading whole zips; this pays off for few pairs or samples of the big corpora.
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

Global Voices news articles, one document per article (`<date>_<slug>_.xml`; the two sides of a pair have different names, the slugs are translated). The title is a `<TITLE>`, paragraphs are `<P id="...">`; image captions are sentences outside any paragraph:

```xml
<document>
  <URL>https://de.globalvoices.org/2014/02/03/...</URL>
  <TITLE><s id="1.1">Cartoon über NSA-Überwachung einsenden und $1000 gewinnen</s></TITLE>
  <s id="1.2">"Kapitän Keith Alexander auf der Brücke" Cartoon ...</s>
  <P id="1">
    <s id="2.1">The Web We Want lädt Karikaturisten ... ein ...</s>
    <s id="2.2">...</s>
  </P>
```

Paragraphs are `<P>` and `<TITLE>`; captions form their own (implicit) paragraphs. Translations sometimes merge or split paragraphs, which gives n:m paragraph groups.

## Results

de-en: 2,755 articles, 22,702 paragraph segments (93% 1:1), median 37 tokens, 40% single sentences; `UNIT=doc`: 4,933 segments, median 208 tokens.

## Files

* `Makefile`: settings for GlobalVoices, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
