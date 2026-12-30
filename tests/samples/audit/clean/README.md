# Tides

Tides shows today's high and low tides from a file on your computer.

## What you need

Python 3.11 or later. It needs no other packages, and sends nothing online.

## Start

Make a file with one tide on each row: a local time, then a height in metres.

```
2026-12-18T06:40,5.1
2026-12-18T12:55,1.2
```

Then run `python tides.py tides.csv`.

## Test

Run `python -m pytest`. This needs `pytest`.
