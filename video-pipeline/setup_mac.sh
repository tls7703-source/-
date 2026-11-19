#!/usr/bin/env bash
# One-time setup for macOS. Requires Homebrew (https://brew.sh).
set -e
command -v python3 >/dev/null || brew install python
command -v ffmpeg >/dev/null || brew install ffmpeg
echo "Done. Run: python3 pipeline.py check --project <your folder>"
