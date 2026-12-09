#!/bin/sh
# Fetch fixed, checksum-pinned public fixtures for native Linux amd64 integration.
set -eu
: "${1:?Pass a directory for the CPA and Combo Access test fixtures}"
mkdir -p "$1"
cd "$1"
cpa=CLIProxyAPI_8.1.13_linux_amd64.tar.gz
combo=cpa-combo-access_0.1.13_linux_amd64.zip
curl --fail --silent --show-error --location --retry 3 --max-time 120 -O "https://github.com/router-for-me/CLIProxyAPI/releases/download/v8.1.13/$cpa"
curl --fail --silent --show-error --location --retry 3 --max-time 120 -O "https://github.com/kazimshah39/cpa-plugin-combo-access/releases/download/v0.1.13/$combo"
printf '%s  %s\n' \
  27b21577cc3b25b594a2b028d2e96b0f299b5e40e1d9722dff5a1cb7d0035ee8 "$cpa" \
  ab7bc5247d27125669bd91944e606016e3ffa07118e79b6342543f3c885a573b "$combo" | sha256sum -c -
tar -xzf "$cpa" cli-proxy-api
unzip -p "$combo" cpa-combo-access.so > cpa-combo-access-v0.1.13.so
