#!/bin/sh
# Builds dist/RetroStore.sis (needs Python for S60 1.4.5 on the phone).
# Installs to phone memory (C:) so no memory-card resource fix is needed;
# downloads still go to the memory card. Depends on S60 3rd Edition as a whole
# (ensymble writes platform UID 0x101F7961, any version), so FP1 and FP2 both work.
set -e
cd "$(dirname "$0")"
TOOLS=../tools
PY=$TOOLS/mamba/py27/bin/python2
ENS=$TOOLS/ensymble/src/ensymble.py
VERSION=$(sed -n 's/^VERSION = u"\([0-9.]*\)".*/\1/p' retrostore.py)
[ -n "$VERSION" ] || { echo "VERSION not found"; exit 1; }
echo "building RetroStore $VERSION"
mkdir -p build dist cert
if [ ! -f cert/retrostore_key.pem ]; then
  openssl req -x509 -newkey rsa:1024 -sha1 -nodes \
    -not_before 20080101000000Z -not_after 20371231000000Z \
    -subj "/CN=RetroStore/O=RetroStore" \
    -keyout cert/retrostore_key.pem -out cert/retrostore_cert.pem
  openssl rsa -in cert/retrostore_key.pem -traditional -out cert/retrostore_key.pem
fi
python3 tools/check_py22.py retrostore.py launcher.py
python3 tools/check_ints.py retrostore.py launcher.py
rm -rf build/app && mkdir -p build/app
cp launcher.py build/app/default.py
cp retrostore.py build/app/rstore_app.py
# Native HTTPS module (RetroTLS, FP1-linked so it runs on FP1 and FP2) -> \sys\bin\retrotls.pyd
RTLS=../../retrotls/dist/retrotls.pyd
[ -f "$RTLS" ] || { echo "missing $RTLS (build retrotls first)"; exit 1; }
mkdir -p build/app/root/sys/bin
cp "$RTLS" build/app/root/sys/bin/retrotls.pyd
echo "including retrotls.pyd ($(wc -c < "$RTLS") bytes)"
$PY $ENS py2sis --uid=0xE7A3D5CE --appname=RetroStore --version=$VERSION \
  --caption=RetroStore --shortcaption=RetroStore --vendor=RetroStore --icon=icon.svg \
  --caps=NetworkServices+LocalServices --heapsize=4k,4M --drive=C --extrasdir=root \
  --cert=cert/retrostore_cert.pem --privkey=cert/retrostore_key.pem \
  build/app dist/RetroStore.sis </dev/null >build/py2sis.log 2>&1 || { cat build/py2sis.log; exit 1; }
grep -i warn build/py2sis.log || true
(cd dist && sha256sum RetroStore.sis > SHA256SUMS.txt)
ls -la dist
