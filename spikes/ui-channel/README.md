# Spike: Channel form in two stacks (#45)

Throwaway prototypes measured for ADR-001 in `docs/architecture.md`. Not part of the package.

- `fastapi_htmx.py` + `templates/`: `PYTHONPATH=. python -m uvicorn fastapi_htmx:app --app-dir spikes/ui-channel` (needs `.[ui]`); test: `python -m unittest spikes/ui-channel/test_fastapi_htmx.py`.
- `nicegui_app.py`: needs Python ≥ 3.11 and `pip install nicegui`; `python spikes/ui-channel/nicegui_app.py` serves on 127.0.0.1:8766.

Both save through `newsreel.config_model.save()`, so invalid values are refused the same way.
