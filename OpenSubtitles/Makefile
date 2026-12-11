# -*-makefile-*-
#
# Paragraph-level OpenSubtitles2024 test and development sets
#
#   make all              test set: fetch data, convert all language pairs (jsonl)
#   make SET=dev all      development set (large: downloads ~6 GB of alignments
#                         and ~13 GB of subtitle zip files)
#   make moses            Moses-style plain text (not part of the HF release)
#   make stats            per-pair statistics (${OUTDIR}/stats.${SET}.tsv)
#   make hf-card          Hugging Face dataset card (${OUTDIR}/README.md)
#   make hf-upload        upload ${OUTDIR} to a gated HF dataset (HF_REPO)
#
#   make SET=train list-pairs                  language pairs in OPUS OpenSubtitles
#   make SET=train LANGPAIRS="de-fi" all       training data from OPUS (see below)
#
# The subtitle zip files are password-protected (see the OpenSubtitles-devtest
# README for the password). Put the password in a file named by
# ZIP_PASSWORD_FILE (default: .zip-password, ignored by git) or export it as
# OPUS_ZIP_PASSWORD. It is never passed on the command line.

SHELL   := /bin/bash
PYTHON  ?= python3
JOBS    ?= 8

SET     ?= test
RELEASE ?= OpenSubtitles2024-paragraphs-devtest
WORKDIR ?= work
OUTDIR  ?= ${RELEASE}
MOSESDIR ?= ${RELEASE}-moses

DEVTEST_REPO ?= https://github.com/Helsinki-NLP/OpenSubtitles-devtest.git
STORAGE      ?= https://object.pouta.csc.fi/OPUS-OpenSubtitles-devtest
ZIP_URL      ?= ${STORAGE}/devtest-raw/encrypted
FULL_ALIGN_URL ?= ${STORAGE}/devtest-xml
ZIP_PASSWORD_FILE ?= .zip-password

## languages to leave out; en_ze / zh_ze are the English and Chinese halves
## of bilingual Chinese-English subtitles
EXCLUDE_LANGS ?= en_ze zh_ze

## restrict to some language pairs, e.g. make SET=dev LANGPAIRS="ca-sk de-fi" all
LANGPAIRS ?=

## dev set: keep only the N best-aligned document pairs per language pair (0 = all)
DEV_MAX_DOCS ?= 0

## options for opensubs_segments.py (see README.md), e.g. --unaligned inside
SEGMENT_OPTS ?=

## training data (SET=train) from the OPUS release of OpenSubtitles
## TRAIN_FETCH=range: fetch only the needed documents with HTTP range requests
## TRAIN_FETCH=zip:   download the full raw zip files and read them directly
OPUS_RELEASE ?= v2024
OPUS_URL     ?= https://object.pouta.csc.fi/OPUS-OpenSubtitles/${OPUS_RELEASE}
TRAIN_OUTDIR ?= OpenSubtitles2024-paragraphs-train
TRAIN_FETCH  ?= range

## Hugging Face upload
HF_REPO  ?= Helsinki-NLP/OpenSubtitles2024-paragraphs-devtest
HF_GATED ?= auto

SCRIPTDIR := $(dir $(abspath $(lastword ${MAKEFILE_LIST})))
SEGMENT   := ${PYTHON} ${SCRIPTDIR}opensubs_segments.py
FETCH     := ${PYTHON} ${SCRIPTDIR}fetch_docs.py
SPLIT     := ${PYTHON} ${SCRIPTDIR}split_devtest.py
HFDATA    := ${PYTHON} ${SCRIPTDIR}hf_dataset.py

ifeq (${SET},train)
  OUTDIR   := ${TRAIN_OUTDIR}
  MOSESDIR := ${TRAIN_OUTDIR}-moses
  ## parallel segmentation within a language pair (big training pairs)
  SEGMENT_OPTS += -j ${JOBS}
endif

DEVTEST_DIR   := ${WORKDIR}/OpenSubtitles-devtest
TEST_ALIGNDIR := ${DEVTEST_DIR}/devtest-xml/test
DEV_ALIGNDIR  := ${WORKDIR}/dev-alignments
ALIGNDIR      := $(if $(filter dev,${SET}),${DEV_ALIGNDIR},${TEST_ALIGNDIR})
XMLDIR        := ${WORKDIR}/xml
ZIPDIR        := ${WORKDIR}/zips
CLONE_DONE    := ${WORKDIR}/alignments.test.done
FETCH_DONE    := ${WORKDIR}/xml.${SET}.done
TRAIN_ALIGNDIR := ${WORKDIR}/train-alignments
TRAIN_XMLDIR   := ${WORKDIR}/train-xml
TRAIN_ZIPDIR   := ${WORKDIR}/train-zips

## language pairs: those of the test set (the dev set is derived per test pair)
ALL_PAIRS  := $(patsubst ${TEST_ALIGNDIR}/%.xml.gz,%,$(wildcard ${TEST_ALIGNDIR}/*.xml.gz))
PAIRS      := $(if ${LANGPAIRS},${LANGPAIRS},$(filter-out \
		$(foreach l,${EXCLUDE_LANGS},$l-% %-$l),${ALL_PAIRS}))
LANGS      := $(sort $(subst -, ,${PAIRS}))
ifeq (${SET},train)
  ALIGNDIR := ${TRAIN_ALIGNDIR}
  PAIRS    := ${LANGPAIRS}
  LANGS    := $(sort $(subst -, ,${PAIRS}))
endif
PAIR_ALIGN := $(patsubst %,${ALIGNDIR}/%.xml.gz,${PAIRS})
JSONL      := $(patsubst %,${OUTDIR}/${SET}/%.jsonl.gz,${PAIRS})
MOSES      := $(patsubst %,${MOSESDIR}/${SET}/%/${SET}.ids,${PAIRS})

## the test set needs few documents per language: fetch them with HTTP range
## requests; the dev set needs most of them: download the zip files
ZIP_SOURCE := $(if $(filter dev,${SET}),${ZIPDIR},${ZIP_URL})
ZIPFILES   := $(if $(filter dev,${SET}),$(patsubst %,${ZIPDIR}/%.zip,${LANGS}),)

DOC_OPTS = -d ${XMLDIR}

ifeq (${SET},train)
ifeq (${TRAIN_FETCH},zip)
  ## read documents straight from the downloaded (unencrypted) zip files
  ZIPFILES   := $(patsubst %,${TRAIN_ZIPDIR}/%.zip,${LANGS})
  FETCH_DONE := ${WORKDIR}/zips.train.done
  DOC_OPTS    = $(foreach l,$(subst -, ,$*),-z ${TRAIN_ZIPDIR}/$l.zip)
else
  ZIP_SOURCE := ${OPUS_URL}/raw
  ZIPFILES   :=
  XMLDIR     := ${TRAIN_XMLDIR}
  DOC_OPTS    = -d ${TRAIN_XMLDIR}
endif
endif

PASSWORD_OPT = $(if $(wildcard ${ZIP_PASSWORD_FILE}),--password-file ${ZIP_PASSWORD_FILE},)

.PHONY: list-pairs all clone alignments xml convert jsonl moses stats hf-card hf-upload \
	check-password clean clean-all

## recursive calls: the list of pairs is known only after the clone
ifeq (${SET},train)
all:
	@if [ -z "${LANGPAIRS}" ]; then \
	  echo 'set LANGPAIRS, e.g. make SET=train LANGPAIRS="de-fi" all (see: make SET=train list-pairs)'; \
	  exit 1; \
	fi
	${MAKE} alignments
	${MAKE} xml
	${MAKE} jsonl
	${MAKE} stats
else
all: clone
	${MAKE} alignments
	${MAKE} xml
	${MAKE} jsonl
	${MAKE} stats
endif

clone: ${CLONE_DONE}

## sparse clone: only devtest-xml/test of the devtest repository
${CLONE_DONE}:
	mkdir -p ${WORKDIR}
	if [ ! -d ${DEVTEST_DIR}/.git ]; then \
	  git clone --depth 1 --filter=blob:none --sparse ${DEVTEST_REPO} ${DEVTEST_DIR}; \
	fi
	cd ${DEVTEST_DIR} && git sparse-checkout add devtest-xml/test
	touch $@

alignments: ${PAIR_ALIGN}

## dev alignments: all document pairs of the full alignment file that are not
## in the test set (the full file is removed afterwards to save space)
${DEV_ALIGNDIR}/%.xml.gz: ${TEST_ALIGNDIR}/%.xml.gz
	mkdir -p ${WORKDIR}/full $(dir $@)
	curl -sSf -o ${WORKDIR}/full/$*.xml.gz ${FULL_ALIGN_URL}/$*.xml.gz
	${SPLIT} ${WORKDIR}/full/$*.xml.gz $< --max-docs ${DEV_MAX_DOCS} | gzip -c > $@.tmp
	mv $@.tmp $@
	rm -f ${WORKDIR}/full/$*.xml.gz

## training data: sentence alignments from OPUS (pair names in alphabetical
## order, as in OPUS, e.g. de-fi)
${TRAIN_ALIGNDIR}/%.xml.gz:
	mkdir -p $(dir $@)
	curl -sSf -o $@.part ${OPUS_URL}/xml/$*.xml.gz
	mv $@.part $@

## language pairs available in the OPUS release (with alignment size in MB)
list-pairs:
	@${PYTHON} ${SCRIPTDIR}list_opus_pairs.py ${OPUS_URL}

${TRAIN_ZIPDIR}/%.zip:
	mkdir -p $(dir $@)
	curl -sSf -C - -o $@.part ${OPUS_URL}/raw/$*.zip
	mv $@.part $@

${WORKDIR}/zips.train.done: ${ZIPFILES}
	touch $@

check-password:
	@if [ ! -s "${ZIP_PASSWORD_FILE}" ] && [ -z "$$OPUS_ZIP_PASSWORD" ]; then \
	  echo "No zip password: create ${ZIP_PASSWORD_FILE} or export OPUS_ZIP_PASSWORD"; \
	  exit 1; \
	fi

${ZIPDIR}/%.zip:
	mkdir -p $(dir $@)
	curl -sSf -C - -o $@.part ${ZIP_URL}/$*.zip
	mv $@.part $@

## extract the subtitle files referenced in the alignments into ${XMLDIR}
xml: ${FETCH_DONE}

${WORKDIR}/xml.test.done ${WORKDIR}/xml.dev.done ${WORKDIR}/xml.train.done: \
		${PAIR_ALIGN} ${ZIPFILES} | $(if $(filter train,${SET}),,check-password)
	${FETCH} ${PAIR_ALIGN} --zip-url ${ZIP_SOURCE} -o ${XMLDIR} \
		${PASSWORD_OPT} -j ${JOBS} $(if $(filter train,${SET}),--chunk 100,)
	touch $@

convert: jsonl

jsonl: ${JSONL}
moses: ${MOSES}

${OUTDIR}/${SET}/%.jsonl.gz: ${ALIGNDIR}/%.xml.gz | ${FETCH_DONE}
	@mkdir -p $(dir $@) ${WORKDIR}/logs
	${SEGMENT} $< ${DOC_OPTS} ${SEGMENT_OPTS} -f jsonl -o $@.tmp.gz \
		2> ${WORKDIR}/logs/${SET}.$*.jsonl.log
	mv $@.tmp.gz $@

${MOSESDIR}/${SET}/%/${SET}.ids: ${ALIGNDIR}/%.xml.gz | ${FETCH_DONE}
	@mkdir -p $(dir $@) ${WORKDIR}/logs
	${SEGMENT} $< ${DOC_OPTS} ${SEGMENT_OPTS} -f moses -o $(dir $@)${SET} \
		2> ${WORKDIR}/logs/${SET}.$*.moses.log
	touch $@

stats: ${OUTDIR}/stats.${SET}.tsv

## training data: statistics over all pairs converted so far
STATS_FILES := $(if $(filter train,${SET}),$(sort ${JSONL} $(wildcard ${OUTDIR}/${SET}/*.jsonl.gz)),${JSONL})

${OUTDIR}/stats.${SET}.tsv: ${STATS_FILES}
	${HFDATA} stats $^ > $@

## the card covers all sets with a stats file in ${OUTDIR}
hf-card:
	${HFDATA} card ${OUTDIR} --repo ${HF_REPO} > ${OUTDIR}/README.md

## needs: pip install huggingface_hub, and `hf auth login` (or HF_TOKEN)
hf-upload: hf-card
	${HFDATA} upload ${OUTDIR} --repo ${HF_REPO} --gated ${HF_GATED}

clean:
	rm -rf ${OUTDIR}/${SET} ${OUTDIR}/stats.${SET}.tsv ${MOSESDIR}/${SET}

clean-all:
	rm -rf ${OUTDIR} ${MOSESDIR} ${WORKDIR}
