#!/bin/zsh
# The TV app's own signing certificate (2026-10-30).
#
# Signed ad hoc, the app is known to macOS by its exact bytes, so every
# rebuild is a new app and the camera and the microphone ask again. Signed
# by one fixed certificate, macOS reads every build as the same app: "this
# bundle id, signed by this certificate". The grants then survive a rebuild.
#
# The certificate is made here and trusted by nothing else. It lives in a
# keychain of its own, not the login keychain, with a random password beside
# it. So build.sh can sign over ssh, inside the deploy hook, with no dialog.
#
#   ./signing.sh            make it, once (does nothing if it is there)
#   ./signing.sh sign APP   sign APP with it, or ad hoc on a machine without it
set -e

DIR="$HOME/Library/Application Support/BurseStage/signing"
KEYCHAIN="$DIR/stage.keychain-db"
PASS="$DIR/pass"
NAME="Burse Stage"

sign() { codesign --force --deep --keychain "$KEYCHAIN" -s "$NAME" "$APP" }

if [[ "$1" == "sign" ]]; then
  APP="$2"
  if [[ -f "$KEYCHAIN" && -f "$PASS" ]] && security unlock-keychain -p "$(<"$PASS")" "$KEYCHAIN"; then
    sign 2>/dev/null && exit 0
    # Over ssh (the deploy hook), the Mini's codesign finds no identity in a
    # keychain off the user's keychain list, --keychain or not (2026-10-30).
    # So it joins the list for this one signature and leaves it at once: a
    # locked keychain on the list can ask for its password on the TV.
    list=("${(@f)$(security list-keychains -d user | sed -e 's/^ *"//' -e 's/"$//')}")
    list=(${list:#})
    trap 'security list-keychains -d user -s "${list[@]}"' EXIT
    security list-keychains -d user -s "${list[@]}" "$KEYCHAIN"
    if sign; then exit 0; fi
  fi
  # A runnable app beats none: an unsigned build does not start at all.
  [[ -f "$KEYCHAIN" ]] && echo "WARNING: the $NAME certificate did not sign; signing ad hoc, so the camera and the microphone will ask again" >&2
  codesign --force --deep -s - "$APP"
  exit 0
fi

if [[ -f "$KEYCHAIN" ]]; then
  echo "already made: $KEYCHAIN"
  exit 0
fi

mkdir -p "$DIR"
chmod 700 "$DIR"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

cat > "$WORK/cert.cnf" <<EOF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = $NAME
[ext]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
EOF

# LibreSSL, the system one: its .p12 is a kind `security import` can read.
/usr/bin/openssl req -x509 -newkey rsa:2048 -nodes -days 7300 \
  -keyout "$WORK/key.pem" -out "$WORK/cert.pem" -config "$WORK/cert.cnf" 2>/dev/null
P12=$(/usr/bin/openssl rand -hex 16)
/usr/bin/openssl pkcs12 -export -inkey "$WORK/key.pem" -in "$WORK/cert.pem" \
  -out "$WORK/id.p12" -passout "pass:$P12" -name "$NAME"

(umask 077; /usr/bin/openssl rand -hex 24 > "$PASS")
security create-keychain -p "$(<"$PASS")" "$KEYCHAIN"
security set-keychain-settings "$KEYCHAIN"   # no lock on a timer or on sleep
security unlock-keychain -p "$(<"$PASS")" "$KEYCHAIN"
security import "$WORK/id.p12" -k "$KEYCHAIN" -P "$P12" -T /usr/bin/codesign >/dev/null
# codesign may use the key with no dialog, which is what lets ssh sign.
security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$(<"$PASS")" "$KEYCHAIN" >/dev/null

echo "made: $NAME, in $KEYCHAIN"
security find-identity -p codesigning "$KEYCHAIN" | grep "$NAME"
