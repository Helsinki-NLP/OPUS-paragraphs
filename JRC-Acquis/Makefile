# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS JRC-Acquis (v3.0)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=de-en all
#   make all

CORPUS       := JRC-Acquis
OPUS_RELEASE ?= v3.0
UNIT         ?= doc

## markup
PARA_OPTS    ?= --para-tag p,head --group-tag none --chapter-tag div
SEGMENT_OPTS ?= 

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk
