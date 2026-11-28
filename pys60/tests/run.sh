#!/bin/sh
set -e
cd "$(dirname "$0")/.."
PY2=../../retrosend/tools/mamba/py27/bin/python2
python3 tools/check_py22.py retrostore.py launcher.py
python3 tools/check_ints.py retrostore.py launcher.py
"$PY2" tests/test_store.py
