#!/bin/sh
mkdir -p "$HOME/.cache/geezkey"
exec /home/abpro/Documents/GeezKey/.venv/bin/python -u /home/abpro/Documents/GeezKey/scripts/ibus_spike.py "$@" >> "$HOME/.cache/geezkey/spike.log" 2>&1
