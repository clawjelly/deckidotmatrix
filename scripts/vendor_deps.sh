#!/bin/sh
# Vendor bleak + Pillow (Linux x86_64 wheels for the Steam Deck) into py_modules.
set -e
cd "$(dirname "$0")/.."
pip install --target py_modules --upgrade --only-binary=:all: \
  --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 --python-version 3.14 \
  -r requirements.txt

# Decky Loader's bundled Python has no xml.etree (needed by dbus_fast), so ship a copy.
python3 - <<'PY'
import os, shutil, xml
shutil.copytree(os.path.join(xml.__path__[0], "etree"), "py_modules/stdlib_xml/etree",
                dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
PY
