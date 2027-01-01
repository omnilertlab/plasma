#!/bin/sh
# Plasma installer — downloads the release binary, verifies SHA256, installs
# to ~/.local/bin (or $PLASMA_INSTALL_DIR). No sudo, no account, no telemetry.
set -eu

REPO="omnilertlab/plasma"
INSTALL_DIR="${PLASMA_INSTALL_DIR:-$HOME/.local/bin}"

os="$(uname -s)"
arch="$(uname -m)"
case "$os/$arch" in
  Linux/x86_64) asset="plasma-linux-x86_64" ;;
  Linux/aarch64|Linux/arm64) asset="plasma-linux-arm64" ;;
  Darwin/arm64) asset="plasma-macos-arm64" ;;
  Darwin/x86_64) asset="plasma-macos-x86_64" ;;
  *)
    echo "plasma: no prebuilt binary for $os/$arch yet." >&2
    echo "Build from source: https://github.com/$REPO#install" >&2
    exit 1
    ;;
esac

base="https://github.com/$REPO/releases/latest/download"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

echo "Downloading $asset from github.com/$REPO ..."
curl -fsSL "$base/$asset" -o "$tmp/plasma"
if curl -fsSL "$base/SHA256SUMS" -o "$tmp/SHA256SUMS" 2>/dev/null; then
  expected="$(grep " $asset\$" "$tmp/SHA256SUMS" | awk '{print $1}' || true)"
  if [ -n "$expected" ]; then
    if command -v sha256sum >/dev/null 2>&1; then
      actual="$(sha256sum "$tmp/plasma" | awk '{print $1}')"
    else
      actual="$(shasum -a 256 "$tmp/plasma" | awk '{print $1}')"
    fi
    if [ "$actual" != "$expected" ]; then
      echo "plasma: SHA256 mismatch for $asset — refusing to install." >&2
      echo "  expected $expected" >&2
      echo "  actual   $actual" >&2
      exit 1
    fi
    echo "SHA256 verified."
  fi
fi

mkdir -p "$INSTALL_DIR"
chmod +x "$tmp/plasma"
mv "$tmp/plasma" "$INSTALL_DIR/plasma"
echo "Installed: $INSTALL_DIR/plasma"
case ":$PATH:" in
  *":$INSTALL_DIR:"*) ;;
  *) echo "Note: $INSTALL_DIR is not on your PATH. Add it, or run $INSTALL_DIR/plasma directly." ;;
esac
echo "Next: plasma doctor && plasma"
