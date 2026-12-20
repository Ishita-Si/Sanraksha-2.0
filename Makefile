.PHONY: install install-all test lint check-rules eval cases api ui docker
install:        ## core + dev tools (enough to run tests and the eval)
	pip install -e ".[dev]"
install-all:    ## everything incl. Whisper ASR (large download on first run)
	pip install -e ".[dev,all]"
test:
	pytest -q
lint:
	ruff check src tests eval ui
check-rules:
	python -m sanraksha.rules.check
cases:          ## regenerate eval/cases/cases.jsonl from eval/make_cases.py
	python eval/make_cases.py
eval:           ## writes docs/evaluation.md (text pipeline, no network)
	python eval/run_eval.py
api:
	uvicorn sanraksha.api.app:app --reload --port 8000
ui:
	streamlit run ui/app.py
docker:
	docker compose up --build
