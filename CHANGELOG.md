# Changelog

## 0.2.0 (November 2026)

First version with working code.

- Corridor simulator for Howrah to New Delhi over the Grand Chord: 27 stations, 60 trains a day, disturbance model, timetable builder
- Three dispatching rules: first come first served, priority by class, and a delay-aware rule that weighs passenger-minutes
- DASSE stop-skipping engine, following section 5 of the proposal, with the changes listed in `docs/method.md`
- Delay prediction: feature builder, persistence and ridge baselines, gradient boosting
- `experiments/run_all.py`, which reproduces every table and figure in `docs/results.md`
- CLI (`railmind timetable`, `railmind simulate`) and a small FastAPI app
- 25 tests and a GitHub Actions workflow
- Fixed `pyproject.toml` (it pointed at a build backend that doesn't exist) and the repository links
- README rewritten around actual results. Figures that didn't match their sources were corrected (see `docs/data_sources.md`)
- Removed the banner image
- Moved the proposal PDF to `docs/proposal_v3.pdf`

## 0.1.0 (June 2026)

- Design proposal (`docs/proposal_v3.pdf`) and README. No code yet.
