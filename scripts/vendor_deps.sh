#!/bin/sh
# Vendor bleak + Pillow (Linux x86_64 wheels for the Steam Deck) into py_modules.
set -e
cd "$(dirname "$0")/.."
pip install --target py_modules --upgrade --only-binary=:all: \
  --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 --python-version 3.11 \
  -r requirements.txt
