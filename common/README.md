# Shared tools for aligned paragraphs from OPUS corpora

The corpus directories (`../TED2020`, `../EMEA`, `../JRC-Acquis`, `../MultiUN`, `../UNPC`, `../GlobalVoices`, `../SETIMES`, `../Tanzil`, `../News-Commentary`, `../EUbookshop`) each have a small `Makefile` with the settings for their markup, which includes `opus-paragraphs.mk` from here. Everything needs only the Python 3 standard library, except `--detokenize` (sacremoses, used for EUbookshop) and the Hugging Face upload (huggingface_hub).

| corpus | release | documents | paragraphs | groups | default unit | de-en test (segments, median tokens) |
|---|---|---|---|---|---|---|
| TED2020 | v1 | talk | transcript line (from sentence id) | | `doc` | 12,863, 469 |
| EMEA | v3 | PDF document | text block (from sentence id `s<block>.<n>`) | | `doc` | 68,197, 94 (`paragraph`: 668,751, 8) |
| JRC-Acquis | v3.0 | CELEX act | `<p n>`, `<head>`; chapter `<div type>` | | `doc` | 39,455, 456 (`paragraph`: 621,883, 17) |
| MultiUN | v1 | UN document | `<p n>` | | `doc` | 16,787, 394 (`paragraph`: 137,824, 30) |
| UNPC | v1.0 | UN document | `<p id>` | | `doc` | en-es sample of 2,000 docs: 38,422, 221 (`paragraph`: 218,235, 17) |
| GlobalVoices | v2018q4 | article | `<P>`, `<TITLE>` | | `paragraph` | 22,702, 37 (`doc`: 4,933, 208) |
| SETIMES | v2 | one per pair: restored articles | sentence | `<article>` (setimes_articles.py) | `group` | bg-en: 13,380, 442 |
| Tanzil | v1 | translation | verse (from sentence id) | sura (from sentence id) | `group` | 1,679, 455 |
| News-Commentary | v16 | article | `<p>`, `<HEADLINE>` | | `paragraph` | 111,181, 63 (`doc`: 18,578, 432) |
| EUbookshop | v2 (tokenized xml) | publication | `<p>` | | `paragraph` | de-fr sample of 300 docs: 251,290, 39 |

Not included: **EuroPat** (all OPUS releases v1-v3 are one bag of deduplicated sentences per language, without documents or order). Europarl has its own directory (`../Europarl`) with the first version of the tool; `opus_paragraphs.py` here does everything that one does (Europarl settings: `--para-tag P --group-tag SPEAKER --chapter-tag CHAPTER --group-key ID --unit group --same-group`), and its Makefile defaults to `UNIT=speaker`, but names the group fields `src_group` / `trg_group` / `same_group` instead of `src_speaker` / `trg_speaker` / `same_speaker`.

## Files

* `opus_paragraphs.py`: the extraction tool (see below)
* `fetch_docs.py`: fetch only the documents an alignment file needs from remote OPUS zips (HTTP range requests), into a directory tree that `opus_paragraphs.py -d` reads; `--max-docs N` for samples
* `list_opus_pairs.py`: language pairs of an OPUS release (object storage listing)
* `hf_dataset.py`: `stats`, `card` (with the corpus description from `<corpus>/card.md`) and `upload`
* `opus-paragraphs.mk`: the shared Makefile workflow

## Makefile variables

`CORPUS`, `OPUS_RELEASE`, `UNIT=paragraph|group|doc`, `MAX_SIZE` (500 tokens), `PARA_OPTS` (markup), `SEGMENT_OPTS`, `GROUP_NAME`, `DOC_FORMAT=raw|xml`, `FETCH=zip|docs`, `MAX_DOCS`, `LANGPAIRS`, `EXCLUDE_PAIRS`, `JOBS`, `WORKDIR` (`work`), `OUTDIR` (`<CORPUS>-<unit name>`), `HF_REPO`, `HF_GATED` (`none`).

Targets: `list-pairs`, `all`, `data`, `jsonl`, `moses`, `stats`, `hf-card`, `hf-upload`, `clean`, `clean-all`.

## opus_paragraphs.py

For every document pair (one `<linkGrp>` of the sentence alignment) the sentence links connect the paragraphs of the two documents; the connected groups ("beads") are kept if all their sentences are aligned, their paragraphs are consecutive on both sides, they do not cross another group and they are at most `--max-size` tokens long. Then:

* `--unit paragraph`: one segment per bead,
* `--unit group` (= `speaker`): consecutive beads of the same group element (speaker turn, article, sura), with the same `--group-key` on both sides, up to `--max-size`,
* `--unit doc`: consecutive beads of the document (within a chapter), up to `--max-size`.

Segments never skip a dropped bead: a chunk ends where something could not be aligned.

Markup options:

| option | meaning |
|---|---|
| `--para-tag` | paragraph elements (comma-separated, case-insensitive; `none` for no element); the id is the `id` or `n` attribute |
| `--group-tag`, `--group-key` | group elements and the attribute that identifies the same group in both languages |
| `--chapter-tag` | chapter elements (id: `ID`, `id`, `n` or `type`) |
| `--para-from-id REGEX` | paragraphs from sentence ids: consecutive sentences with the same `group(1)` form a paragraph (TED2020 `'^(\d+)'`, EMEA `'^s?(\d+)\.'`, one sentence per paragraph `'(.+)'`) |
| `--group-from-id REGEX` | groups from sentence ids (Tanzil suras `'^s?(\d+)\.'`); the group key is then `id` |

Other options: `--same-group` (drop segments outside one common group), `--max-paras`, `--min-size`, `--min-doc-score` (UNPC linkGrp scores), `--unique-docs` (use every document once; Tanzil), `--max-doc-sents`, `--max-docs N` (first N linkGrps, as `fetch_docs.py --max-docs`), `--detokenize` (Moses detokenizer for tokenized XML), `-z` zip files (local, or an http(s) URL read with range requests; slow for many documents, prefer `fetch_docs.py`), `-d` document directories, `-f jsonl|tsv|moses`, `-j` workers.

The alignment reader accepts files without `</cesAlign>` and `<linkGrp>` elements without an end tag (EUbookshop). Linkgroups without any non-empty link are skipped.

Output fields (jsonl): `src_lang`, `trg_lang`, `src_doc`, `trg_doc`, `seg`, `chapter`, `align`, `n_beads`, `src_paras`, `trg_paras`, `src_para_lens`, `trg_para_lens`, `src_group`, `trg_group`, `same_group`, `links`, `n_links`, `src_ids`, `trg_ids`, `size`, `src_sents`, `trg_sents`, `src_text`, `trg_text` (sentences joined with newlines). The log (stderr) lists the counts of documents, beads, kept and dropped beads (`dropped_unaligned`, `dropped_noncontiguous`, `dropped_crossing`, `dropped_too_long`, `dropped_group`) and the most frequent `align_N-M`.
