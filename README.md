# Tracking Interval Check

**A change in coordinates at a reference-space reset is not proof of movement.** Check normalized, annotated position evidence offline before comparing positions. This tool does not access devices or recommend fixes. Python 3.10+, standard library only.

```sh
python tracking.py example.json
python -m unittest -v
```

The fictional seven-sample demo includes loss of tracking, invalid data, and a reference reset effective at tick 130. A numeric-only baseline flags three adjacent jumps, including the reset; the checked report compares just one pair and it is below threshold. This is a synthetic comparison, not device or competitor performance.

## Normalize an input capture

One object: `session` and `space` are opaque tokens; `max_gap_ticks` is the maximum permitted adjacent time gap (positive integer); `threshold_mm` is a nonnegative integer; `change_history` is `complete` or `unknown` for the interval. All samples are from the named session, space, observed object and homogeneous time/position basis. Those facts and completeness must be established by the caller.

- `changes` is a list of `{session,space,tick}`. The same session and space only affect this capture. The integer tick is the **effective change time**, not the time the event reached the collector; `null` means it is missing. A relevant null or unknown history withholds all comparisons and returns `reference_change` as a missing evidence code.
- `samples` is a nonempty list of `{tick,valid,tracked,position_mm}` in strictly increasing time order. Flags describe only **position**, not orientation. `position_mm` is three signed integer millimeter coordinates or `null` for invalid samples. Coordinates on invalid samples are not used to compute differences. Valid-but-untracked samples never provide a comparison endpoint. Tracked-but-invalid is rejected.
- Tick values are nonnegative integers up to 2^63−1 in one monotonic clock; each coordinate is bounded to ±10^9. Maximum 20,000 entries per array and 6 MB input. IDs are alphanumeric with optional dot, underscore or hyphen, max 60. No native runtime parser is included; supply normalized inputs and a meaningful gap/threshold.

[Khronos location flags](https://registry.khronos.org/OpenXR/specs/1.1/man/html/XrSpaceLocationFlagBits.html) distinguish valid from tracked components. [Khronos reference-space changes](https://registry.khronos.org/OpenXR/specs/1.1/man/html/XrEventDataReferenceSpaceChangePending.html) take effect for queries at or after the change time. No cross-boundary transform is assumed by this checker, even if a runtime might supply one.

## Read a report

`evaluate(doc)` or CLI output uses one-based sample indices, state and interval number. Only adjacent observed samples with two actively tracked positions, known reference history, no reset between their ticks and no excessive gap are compared; never bridges discarded rows. The report shows reasons or whether the squared Euclidean difference strictly exceeds the squared threshold. It does not include positions, exact ticks, session labels or reference-space labels. This minimizes output, not full anonymization of other files. `CHECKED` means a comparable pair was evaluated, not that a reported motion was safe or that a device is healthy. `NO_COMPARABLE_PAIR` and `REVIEW` never claim no movement.

Exit 0 returns a valid report, including review. Invalid input (including duplicate JSON fields) or I/O failure exits 2; `-` reads stdin. The checker trusts caller scope, ordering, valid flags and history coverage; it performs no spatial calibration, unit conversion, orientation analysis or real-device diagnosis.

MIT · walker512. Original tool for fictional support evidence; not an official device integration or competition entry.
