#!/bin/sh
mkdir -p "$HOME/.cache/geezkey"
exec /home/abpro/Documents/GeezKey/.venv/bin/python -u /home/abpro/Documents/GeezKey/src/geezkey/ibus/engine.py "$@" >> "$HOME/.cache/geezkey/engine.log" 2>&1
