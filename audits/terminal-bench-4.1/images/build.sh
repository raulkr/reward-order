#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "$1" in
  12) BASE='python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14'
      ;;
  13) BASE='python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534'
      ;;
  *) exit 2;;
esac
docker build -t reward-order:tb41-py$1 --build-arg BASE="$BASE" --build-arg MINOR="$1" .
