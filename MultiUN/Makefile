# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS MultiUN (v1)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=de-en all
#   make all

CORPUS       := MultiUN
OPUS_RELEASE ?= v1
UNIT         ?= doc

## markup
PARA_OPTS    ?= --para-tag p --group-tag none --chapter-tag none
SEGMENT_OPTS ?= 

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk
