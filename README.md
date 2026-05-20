# ScSDiffPy

ScSDiffPy is a lightweight Python package for measuring differential **S–ScS** time shifts between SV-like and SH-like components.

The package is designed for one-earthquake / many-station workflows. It follows the same broad separation used in RotCorrPy:

- `scsdiff_auto`: download waveforms for one earthquake and many stations, remove the instrument response, rotate to R/T, and save processed event files.
- `scsdiff_filter`: rebuild filtered inputs from saved response-removed raw inputs without downloading again.
- `scsdiff_manual`: open the processed event directory, optionally re-filter the current station, manually pick S and ScS windows, calculate time shifts, and save results.
- `scsdiff_export`: export measured results and optional ScS CMB reflection points.

ScSDiffPy intentionally does not use a JSON project file. Station metadata are controlled by an `stdb` station database, while event data, processed traces, and measurement results are stored as Python pickle files under `DATA/<event_key>/<station_key>/`.

## Processing philosophy

Instrument response removal is done during `scsdiff_auto`, because it may require FDSN response metadata. The auto stage saves a response-removed, unfiltered base input:

```text
ScSDiff_raw_input.pkl
RT_raw.pkl
```

Filtering is intentionally repeatable. The active manual input is:

```text
ScSDiff_input.pkl
RT_data.pkl
```

You can rebuild `ScSDiff_input.pkl` from `ScSDiff_raw_input.pkl` using either `scsdiff_filter` or the **Apply Filter** button in the manual GUI. This lets you test different bands without downloading again.

## Installation

From the source directory:

```bash
python -m pip install -e .
```

Then check the command-line tools:

```bash
scsdiff_auto --help
scsdiff_filter --help
scsdiff_manual --help
scsdiff_export --help
```

## Directory layout

A typical output event directory is:

```text
DATA/
└── EVENT_20200101_123456/
    ├── Event_data.pkl
    ├── IU.ANMO/
    │   ├── Station_data.pkl
    │   ├── Meta_data.pkl
    │   ├── RT_raw.pkl
    │   ├── RT_data.pkl
    │   ├── ScSDiff_raw_input.pkl
    │   ├── ScSDiff_input.pkl
    │   └── ScSDiff_result.pkl
    └── IU.COLA/
        └── ...
```

## Example auto workflow

By default, `scsdiff_auto` tries to remove the instrument response and writes velocity waveforms.

```bash
scsdiff_auto stations.pkl \
  --event-time 2020-01-01T12:34:56 \
  --evla 10.0 --evlo 120.0 --evdp 550 \
  --server EARTHSCOPE \
  --sampling-rate 10 \
  --fmin 0.02 --fmax 0.5 \
  --output DATA
```

To save the active input as unfiltered data:

```bash
scsdiff_auto stations.pkl \
  --event-time 2020-01-01T12:34:56 \
  --evla 10.0 --evlo 120.0 --evdp 550 \
  --server EARTHSCOPE \
  --no-filter \
  --output DATA
```

Use `--no-remove-response` only when your local files are already corrected or response metadata are not available.

## Re-filter without re-downloading

```bash
scsdiff_filter DATA/EVENT_20200101_123456 --fmin 0.03 --fmax 0.3
```

Use `--fmin -1` or `--fmax -1` to disable one corner.

## Example manual workflow

```bash
scsdiff_manual stations.pkl DATA/EVENT_20200101_123456
```

In the GUI, edit `fmin` and `fmax`, then click **Apply Filter** to rebuild the current station from `ScSDiff_raw_input.pkl`.

Keyboard shortcuts:

| Key | Action |
| --- | --- |
| `1` | Select S window |
| `2` | Select ScS window |
| `f` | Finish window selection |
| `c` | Calculate |
| `b` | Previous station |
| `n` | Next station |
| `Ctrl+D` | Delete current result |
| `w/s` | Zoom in/out |
| `a/d` | Pan left/right |

## Measurement definition

For each station, ScSDiffPy calculates the lag that maximizes the normalized cross-correlation between the S and ScS windows separately on the R and T components:

```text
dt_R = lag(ScS_R, S_R)
dt_T = lag(ScS_T, S_T)
diff_dt = dt_R - dt_T
```

The result is saved as `ScSDiff_result.pkl` and can be exported with `scsdiff_export`.
