# -*-makefile-*-
#
# Shared workflow for aligned paragraph-level data from OPUS corpora.
# Included by the Makefile of each corpus (../ted2020/Makefile etc.), which
# sets the corpus, its release and its markup before the include:
#
#   CORPUS        OPUS corpus name (bucket OPUS-${CORPUS})
#   OPUS_RELEASE  release (v1, v2018q4, ...)
#   PARA_OPTS     markup options of opus_paragraphs.py
#   UNIT          paragraph | group | doc (default unit of the corpus)
#   SEGMENT_OPTS  further options of opus_paragraphs.py
#   GROUP_NAME    what a group is (article, sura, ...), for names and the card
#   DOC_FORMAT    raw (untokenized, default) | xml (tokenized; EUbookshop)
#   FETCH         zip:  download the per-language zips (default)
#                 docs: fetch only the documents of a pair from the remote zips
#                       (HTTP range requests; for very large zips)
#                 (anything else: the corpus Makefile provides the rule for
#                  ${DOCDIR}/.done.%, e.g. SETIMES article splitting)
#
# Targets:
#
#   make list-pairs                    language pairs in the OPUS release (+ size in MB)
#   make all                           all language pairs: download, convert (jsonl), stats
#   make LANGPAIRS="de-en fi-sv" all   some language pairs (OPUS order: de-en, not en-de)
#   make UNIT=doc all                  another segment unit
#   make MAX_DOCS=500 LANGPAIRS=en-es all   a sample: the first 500 document pairs
#   make moses                         Moses-style plain text (not part of the HF release)
#   make hf-card                       Hugging Face dataset card (${OUTDIR}/README.md)
#   make hf-upload                     upload ${OUTDIR} to HF_REPO

SHELL   := /bin/bash
PYTHON  ?= python3
JOBS    ?= 4

OPUS_URL   ?= https://object.pouta.csc.fi/OPUS-${CORPUS}/${OPUS_RELEASE}
DOC_FORMAT ?= raw
FETCH      ?= zip

UNIT       ?= paragraph
MAX_SIZE   ?= 500
GROUP_NAME ?= group
PARA_OPTS  ?= --para-tag p --group-tag none --chapter-tag none
SEGMENT_OPTS ?=
## only the first MAX_DOCS document pairs of each language pair (sample)
MAX_DOCS   ?=

ifeq (${UNIT},paragraph)
  UNIT_NAME ?= paragraphs
else ifeq (${UNIT},doc)
  UNIT_NAME ?= chunks
else
  UNIT_NAME ?= ${GROUP_NAME}s
endif

SET      := train
RELEASE  ?= ${CORPUS}-${UNIT_NAME}
WORKDIR  ?= work
OUTDIR   ?= ${RELEASE}
MOSESDIR ?= ${RELEASE}-moses

## Hugging Face upload (not gated: this is training data)
HF_REPO  ?= Helsinki-NLP/${RELEASE}
HF_GATED ?= none
CARD_ABOUT ?= ${CURDIR}/card.md

COMMONDIR := $(dir $(abspath $(lastword ${MAKEFILE_LIST})))
EXTRACT   := ${PYTHON} ${COMMONDIR}opus_paragraphs.py
FETCHDOCS := ${PYTHON} ${COMMONDIR}fetch_docs.py
HFDATA    := ${PYTHON} ${COMMONDIR}hf_dataset.py

ALIGNDIR  := ${WORKDIR}/${OPUS_RELEASE}/xml
ZIPDIR    := ${WORKDIR}/${OPUS_RELEASE}/${DOC_FORMAT}
DOCDIR    := ${WORKDIR}/${OPUS_RELEASE}/docs
PAIRLIST  := ${WORKDIR}/${OPUS_RELEASE}/pairs.txt

## language pairs: LANGPAIRS or all pairs of the release (listed on first use),
## without EXCLUDE_PAIRS
ifeq (${LANGPAIRS},)
  PAIRS = $(filter-out ${EXCLUDE_PAIRS},$(shell test -s ${PAIRLIST} || \
		(mkdir -p $(dir ${PAIRLIST}) && \
		 ${PYTHON} ${COMMONDIR}list_opus_pairs.py ${OPUS_URL} | cut -f1 > ${PAIRLIST}); \
		cat ${PAIRLIST}))
else
  PAIRS = ${LANGPAIRS}
endif

LANGS  = $(sort $(subst -, ,${PAIRS}))
JSONL  = $(patsubst %,${OUTDIR}/${SET}/%.jsonl.gz,${PAIRS})
MOSES  = $(patsubst %,${MOSESDIR}/${SET}/%/${SET}.ids,${PAIRS})

EXTRACT_OPTS = --unit ${UNIT} --max-size ${MAX_SIZE} ${PARA_OPTS} -j ${JOBS} \
		${SEGMENT_OPTS} $(if ${MAX_DOCS},--max-docs ${MAX_DOCS})

## documents of a pair: the two zips (FETCH=zip) or the document directory
ifeq (${FETCH},zip)
  PAIR_DOCS = $${ZIPDIR}/$$(word 1,$$(subst -, ,$$*)).zip $${ZIPDIR}/$$(word 2,$$(subst -, ,$$*)).zip
  DOC_ARGS  = $(foreach z,$(wordlist 2,3,$^),-z $z)
else
  PAIR_DOCS = $${DOCDIR}/.done.$$*
  DOC_ARGS  = -d ${DOCDIR}
endif

.PHONY: all list-pairs data alignments zips jsonl convert moses stats hf-card hf-upload \
	clean clean-all

all: jsonl
	${HFDATA} stats ${OUTDIR}/${SET}/*.jsonl.gz > ${OUTDIR}/stats.${SET}.tsv

list-pairs:
	@${PYTHON} ${COMMONDIR}list_opus_pairs.py ${OPUS_URL}

data: alignments $(if $(filter zip,${FETCH}),zips,docs)
alignments: $(patsubst %,${ALIGNDIR}/%.xml.gz,${PAIRS})
zips: $(patsubst %,${ZIPDIR}/%.zip,${LANGS})
docs: $(patsubst %,${DOCDIR}/.done.%,${PAIRS})

## sentence alignments and documents from OPUS
${ALIGNDIR}/%.xml.gz:
	mkdir -p $(dir $@)
	curl -sSf -o $@.part ${OPUS_URL}/xml/$*.xml.gz
	mv $@.part $@

${ZIPDIR}/%.zip:
	mkdir -p $(dir $@)
	curl -sSf -C - -o $@.part ${OPUS_URL}/${DOC_FORMAT}/$*.zip
	mv $@.part $@

ifeq (${FETCH},docs)
## only the documents of the pair, read from the remote zips
${DOCDIR}/.done.%: ${ALIGNDIR}/%.xml.gz
	mkdir -p ${DOCDIR}
	${FETCHDOCS} $< --zip-url ${OPUS_URL}/${DOC_FORMAT} -o ${DOCDIR} -j 8 \
		$(if ${MAX_DOCS},--max-docs ${MAX_DOCS})
	touch $@
endif

.SECONDARY:

convert: jsonl
jsonl: ${JSONL}
moses: ${MOSES}

.SECONDEXPANSION:
${OUTDIR}/${SET}/%.jsonl.gz: ${ALIGNDIR}/%.xml.gz ${PAIR_DOCS}
	@mkdir -p $(dir $@) ${WORKDIR}/logs
	${EXTRACT} $< ${DOC_ARGS} ${EXTRACT_OPTS} \
		-f jsonl -o $@.tmp.gz 2> ${WORKDIR}/logs/${UNIT}.$*.jsonl.log
	mv $@.tmp.gz $@

${MOSESDIR}/${SET}/%/${SET}.ids: ${ALIGNDIR}/%.xml.gz ${PAIR_DOCS}
	@mkdir -p $(dir $@) ${WORKDIR}/logs
	${EXTRACT} $< ${DOC_ARGS} ${EXTRACT_OPTS} \
		-f moses -o $(dir $@)${SET} 2> ${WORKDIR}/logs/${UNIT}.$*.moses.log
	touch $@

## statistics over all pairs converted so far
stats:
	${HFDATA} stats ${OUTDIR}/${SET}/*.jsonl.gz > ${OUTDIR}/stats.${SET}.tsv

hf-card:
	${HFDATA} card ${OUTDIR} --repo ${HF_REPO} --corpus ${CORPUS} \
		--release ${OPUS_RELEASE} --unit $(if $(filter speaker,${UNIT}),group,${UNIT}) \
		--group-name "${GROUP_NAME}" --max-size ${MAX_SIZE} \
		$(if $(wildcard ${CARD_ABOUT}),--about ${CARD_ABOUT}) > ${OUTDIR}/README.md

## needs: pip install huggingface_hub, and `hf auth login` (or HF_TOKEN)
hf-upload: hf-card
	${HFDATA} upload ${OUTDIR} --repo ${HF_REPO} --gated ${HF_GATED}

clean:
	rm -rf ${OUTDIR} ${MOSESDIR}

clean-all: clean
	rm -rf ${WORKDIR}
