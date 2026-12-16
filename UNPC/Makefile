# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS UNPC (v1.0)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=en-es all
#   make all

CORPUS       := UNPC
OPUS_RELEASE ?= v1.0
UNIT         ?= doc

## markup
PARA_OPTS    ?= --para-tag p --group-tag none --chapter-tag none
SEGMENT_OPTS ?= 

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk
