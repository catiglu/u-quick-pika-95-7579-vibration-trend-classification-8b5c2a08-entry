# vibration-trend-classifier

[![make.fun · u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![rank](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/catiglu/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08-entry/rank.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![reward](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/catiglu/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08-entry/reward.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)

Classify a vibration series into one of five trend labels and estimate the
onset time, for the make.fun
`u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08` bounty.

## Labels

- `sustained_rise` — baseline keeps climbing and ends above its start
- `step_stable` — baseline steps up to a higher plateau then stays flat
- `spike_recovery` — a temporary excursion that returns to the prior level
- `no_change` — baseline stays flat
- `insufficient_data` — too few active readings or too short a span

`onset_time` is a number for the change labels and `null` otherwise.

## Run

```bash
python main.py
```

`main.py` reads every `*.in` file in `MAKEFUN_INPUT_DIR` (default `/input`),
each a UTF-8 JSON line `{"timestamps": [...], "values": [...]}`, and writes the
matching `*.out` file in `MAKEFUN_OUTPUT_DIR` (default `/output`) containing a
UTF-8 JSON line `{"label": ..., "onset_time": ...}`.

Pure Python 3.13 standard library only — no third-party dependencies, no
network, deterministic.

## Method

1. Separate the low inactive noise floor from active readings with a robust
   (MAD-based) cutoff.
2. Gate on rule A (active count) and rule B (active span).
3. Build a wide-window rolling-median baseline for step/rise detection and a
   fine (window-5) baseline so short spikes survive.
4. Detect an interior, prominent, recovering peak for `spike_recovery`; a
   still-rising end for `sustained_rise`; a higher flat end for `step_stable`;
   otherwise `no_change`.
5. Onset is the first active reading at/after the baseline departs its initial
   level (a sustained-hold departure).