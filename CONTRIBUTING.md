# Contributing

Issues and pull requests are welcome. This is a research codebase, so a change that makes a result more honest beats one that makes it look better.

## Setup

```bash
git clone https://github.com/Aranya2801/RAILMIND-AI-Autonomous-Intelligent-Railway-Optimization-Network-FOR-INDIAN-RAILWAYS.git railmind
cd railmind
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Before opening a PR

```bash
ruff check src tests experiments
pytest
python experiments/run_all.py --quick
```

If your change affects simulation output, run the full `python experiments/run_all.py` and commit the updated `results/` and `docs/figures/`. Say in the PR which numbers moved and why.

## Things that would help most

- Bidirectional traffic and a cap on loop lines in `sim.py`
- Real running data to fit the disturbance rates against (NTES archives or similar)
- Another corridor, such as Mumbai to Delhi via Kota, to see whether the findings hold elsewhere
- A learned dispatching policy that beats `DelayAware` on the evaluation seeds

## Style

- Plain Python, numpy and pandas. Keep new dependencies optional where you can.
- Every random draw goes through a seeded `numpy.random.Generator`, so results stay reproducible.
- Tune on seeds below 1000. Seeds 1000-1299 are for evaluation only.
