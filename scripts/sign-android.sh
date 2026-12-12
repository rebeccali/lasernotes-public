#!/bin/sh
# Sign an assembled release with a dedicated personal key outside the code and vault.
set -eu
umask 077
project=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
keydir="${LASER_SIGNING_DIR:-$HOME/Library/Application Support/LaserNotes Signing}"
sdk="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
signer="$sdk/build-tools/35.0.0/apksigner"
out="$project/android/app/build/outputs/apk/release"
test -f "$out/app-release-unsigned.apk" || { echo 'Build android/gradlew assembleRelease first.' >&2; exit 1; }
test -x "$signer" || { echo 'Install Android SDK Build Tools 35.0.0.' >&2; exit 1; }
if [ "${1:-}" = "--init" ]; then
    mkdir "$keydir" || { echo 'Signing directory already exists. Use the existing key without --init.' >&2; exit 1; }
    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$keydir/signing.pem"
    openssl req -new -x509 -sha256 -days 10000 -key "$keydir/signing.pem" -subj '/CN=LaserNotes Personal Android/' -out "$keydir/signing.crt"
fi
test -s "$keydir/signing.pem" && test -s "$keydir/signing.crt" || { echo 'Initialize a personal signing key with --init first.' >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -f "$work/key.pk8"; rmdir "$work"' EXIT
openssl pkcs8 -topk8 -nocrypt -in "$keydir/signing.pem" -outform DER -out "$work/key.pk8"
"$signer" sign --key "$work/key.pk8" --cert "$keydir/signing.crt" --out "$out/LaserNotes.apk" "$out/app-release-unsigned.apk"
"$signer" verify --verbose --print-certs "$out/LaserNotes.apk"
