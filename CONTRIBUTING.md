# Contributing

Thanks for helping. PatchProof is small on purpose, so please read this before starting larger work.

## Setup

```
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

## Tests

```
pytest -m "not container"   # fast tests, no Docker needed (about 2 seconds)
pytest                      # everything; container tests need Docker
```

Container tests run real Docker containers. CI runs them on every push and pull request.

## Before you open a pull request

- Add a test for every behaviour change. A bug fix should include a test that fails without the fix.
- Keep the docs in step with the code: `README.md`, `docs/04_PRD.md` and the examples.
- Do not add features beyond the scope in `docs/01_Project_Idea.md`. Open an issue first.
- Never commit tokens, keys or test data that contains real credentials.

## Security

Report security problems privately, as described in `SECURITY.md`.
