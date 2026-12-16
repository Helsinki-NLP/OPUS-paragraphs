# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS TED2020 (v1)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=de-en all
#   make all

CORPUS       := TED2020
OPUS_RELEASE ?= v1
UNIT         ?= doc

## markup
PARA_OPTS    ?= --para-tag none --group-tag none --chapter-tag none --para-from-id '^(\d+)'
SEGMENT_OPTS ?= 

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk
