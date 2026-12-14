# Contributing

[Home](README.md) · [License](LICENSE)

Use a fresh Python environment and synthetic fixtures. Run the following commands from the source root.

```sh
python -m pip install -e ".[dev]" build
python -m pytest -q
python scripts/acceptance.py
python scripts/classroom.py
python -m build --wheel
python scripts/check-release.py
```

The classroom file is generated. Change the fixture and web sources first, then regenerate it. Review the resulting files and run the browser exercise in [the teaching guide](docs/classroom.md). Use an empty user configuration for installation tests. Never commit private paths, credentials, installation ledgers, personal profiles or raw snapshots. Keep the read-only inspector separate from management actions. Pull requests should include a reproducible case, expected behavior, and tests.
