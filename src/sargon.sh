#!/usr/bin/env bash

# starts the sargon python script

SRC_DIR=$(dirname "$0")
"$SRC_DIR/sargon.py" "$@"
