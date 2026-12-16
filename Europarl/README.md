# Europarl: aligned paragraphs from OPUS Europarl

`opus_paragraphs.py` extracts aligned paragraphs from [OPUS Europarl](https://opus.nlpl.eu/Europarl/corpus/version/Europarl) (v8, 21 languages, 210 language pairs). It uses the chapter, speaker and paragraph markup of the released XML documents and keeps only paragraphs that are consistent with the OPUS sentence alignment. It needs only the Python 3 standard library.

The tool is not specific to Europarl: the element names are options, so the same pipeline can be used for other OPUS corpora with paragraph markup (`CORPUS`, `OPUS_RELEASE` and `PARA_OPTS` in the Makefile).

## Makefile workflow

```bash
cd Europarl
make list-pairs                       # language pairs of OPUS Europarl v8 (+ alignment size in MB)
make LANGPAIRS="de-en fi-sv" all      # some language pairs (OPUS order: de-en, not en-de)
make all                              # all 210 language pairs (default UNIT=speaker: paragraphs of one speaker turn, up to 500 tokens)
make UNIT=paragraph all               # shorter segments: one aligned paragraph each
make moses                            # Moses-style plain text (not part of the HF release)
make hf-card                          # dataset card (OUTDIR/README.md)
make hf-upload                        # upload to HF_REPO (default Helsinki-NLP/Europarl-paragraphs)
```

* The sentence alignments (`xml/xx-yy.xml.gz`) and the untokenized documents (`raw/xx.zip`) are downloaded from `https://object.pouta.csc.fi/OPUS-Europarl/v8/` to `work/v8/`. The raw zips are read directly, without unpacking. All 21 zips are about 1.9 GB, and the alignments for all pairs about 1.8 GB.
* Output goes to `Europarl-speakers/train/xx-yy.jsonl.gz` (or `Europarl-paragraphs/` with `UNIT=paragraph`), with `stats.train.tsv` for all pairs converted so far. Moses-style text goes to `Europarl-speakers-moses/train/xx-yy/train.{xx,yy,ids}`.
* de-en takes about 2 minutes with `JOBS=4`, after the download.

Variables: `UNIT=speaker|paragraph` (default `speaker`), `MAX_SIZE` (500 tokens), `SEGMENT_OPTS` (default `--same-speaker`), `PARA_OPTS` (markup), `JOBS`, `CORPUS`, `OPUS_RELEASE`, `OUTDIR`, `WORKDIR`, `HF_REPO`, `HF_GATED` (default `none`, because this is training data).

## How paragraphs are aligned

Europarl documents are one agenda item of one sitting (`ep-YY-MM-DD-NNN.xml`) and look like this:

```xml
<CHAPTER ID="014">
  <P id="1"><s id="1">Question Time (questions to the Commission)</s></P>
  <SPEAKER ID="395" NAME="Charlie McCreevy">
    <P id="8"><s id="7">...</s><s id="8">...</s></P>
    <P id="9">...</P>
  </SPEAKER>
  <SPEAKER ID="396" NAME="Sarah Ludford" AFFILIATION="ALDE">...</SPEAKER>
```

For every document pair (one `<linkGrp>` of the sentence alignment):

1. **Paragraph groups ("beads").** Every sentence link that is not empty connects the paragraphs of its source sentences with the paragraphs of its target sentences. The connected groups of paragraphs are the smallest units that no sentence link crosses on either side.
2. **Consistency.** A group is kept only if
   * every sentence of its paragraphs is covered by a link (no 1:0 or 0:1 links, and no sentences left out of the alignment),
   * its paragraphs are consecutive on both sides,
   * it does not cross another group (the groups are in the same order on both sides),
   * it is at most `--max-size` tokens long (500, longer side, whitespace tokens), and
   * with `--same-speaker` (the Makefile default): it belongs to one speaker turn, with the same speaker `ID` on both sides. Speaker IDs are shared across the language versions of Europarl.
3. **Segments.** With `--unit paragraph` (the default) every kept group is one segment. With `--unit speaker`, consecutive kept groups of the same speaker turn are joined, as long as nothing was dropped between them and the segment stays within `--max-size`.

Paragraphs without sentences are ignored. Sentences outside any paragraph element form implicit paragraphs.

The OPUS Europarl sentence alignment was made within speaker turns and paragraphs, so almost all groups are 1:1 paragraph pairs. In de-en, 669,337 of 669,459 groups are 1:1. The few n:m groups are mostly sentence alignment errors where the two languages split paragraphs or speaker turns differently. That is why `--same-speaker` is on by default; `--max-paras 1` keeps only 1:1 paragraph pairs.

Results for two pairs (paragraph unit, before `--same-speaker`):

| pair | documents | paragraphs (src) | kept | not linked | partly unaligned | too long | median size |
|---|---:|---:|---:|---:|---:|---:|---:|
| de-en | 10,161 | 717,542 | 669,459 (93%) | 37,066 | 10,138 | 96 | 66 tokens |
| sk-sl | 9,609 | 226,106 | 221,357 (98%) | 4,101 | 646 | 2 | 52 tokens |

With `UNIT=speaker` (and `--same-speaker`), de-en gives 227,792 segments with a median of 194 tokens, and sk-sl 79,472 segments with a median of 147 tokens.

The log in `work/logs/<unit>.xx-yy.jsonl.log` lists these counts per pair (`dropped_unaligned`, `dropped_noncontiguous`, `dropped_crossing`, `dropped_too_long`, `dropped_speaker`, and `align_N-M` for the paragraph counts of the kept segments).

## Usage of opus_paragraphs.py

```bash
# read the documents straight from the OPUS raw zips
python3 opus_paragraphs.py work/v8/xml/de-en.xml.gz -z work/v8/raw/de.zip -z work/v8/raw/en.zip \
    --same-speaker -j 4 -o de-en.jsonl.gz

# Moses-style plain text (out/de-en.de, out/de-en.en, out/de-en.ids)
python3 opus_paragraphs.py de-en.xml.gz -z de.zip -z en.zip -f moses -o out/de-en

# documents in a directory tree (paths as in fromDoc / toDoc, .gz optional)
python3 opus_paragraphs.py de-en.xml.gz -d Europarl/raw --unit speaker
```

Markup options: `--para-tag` (default `P`), `--group-tag` (`SPEAKER`), `--chapter-tag` (`CHAPTER`) and `--group-key` (`ID`). Element names are matched without regard to case, and several can be given with commas.

## Output (jsonl)

One segment per line:

| field | description |
|---|---|
| `src_lang`, `trg_lang`, `src_doc`, `trg_doc` | languages and documents (OPUS paths) |
| `seg` | segment number within the document pair |
| `chapter` | chapter id (agenda item) |
| `align` | number of source and target paragraphs, e.g. `1-1` |
| `n_beads` | number of paragraph groups joined in the segment (1 for `--unit paragraph`) |
| `src_paras`, `trg_paras` | paragraph ids |
| `src_para_lens`, `trg_para_lens` | sentences per paragraph |
| `src_speaker`, `trg_speaker` | attributes of the speaker turn(s), e.g. `ID`, `NAME`, `AFFILIATION`, `LANGUAGE`; `null` outside a speaker turn |
| `same_speaker` | one speaker turn with the same id on both sides |
| `links`, `n_links` | sentence links (`xtargets`) of the segment |
| `src_ids`, `trg_ids` | sentence ids |
| `size` | whitespace tokens of the longer side |
| `src_sents`, `trg_sents` | sentences |
| `src_text`, `trg_text` | sentences joined with a newline character |

`tsv` writes `src<TAB>trg<TAB>src_doc<TAB>trg_doc<TAB>links`. `moses` writes `PREFIX.<src>`, `PREFIX.<trg>` and `PREFIX.ids` (documents, paragraph ids, sentence ids). Sentences in a segment are joined with `--sent-sep`, by default the literal two-character string `\n`, so each segment stays on one line.

The `LANGUAGE` attribute of a speaker turn gives the language the speech was originally given in, where Europarl records it.

## Notes

* The sentence ids of the raw documents are the same as in the tokenized OPUS XML used for the alignment.
* Some documents contain text in another language (for example a Czech line in a Slovene document); this comes from the original Europarl release and is not filtered.
* Streaming: only one linkGrp and its two documents are in memory at a time; `-j N` processes document pairs in parallel and keeps the output order.
