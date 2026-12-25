.PHONY: install dev test seed api ui ml-test

install:
	python -m pip install -r backend/requirements.txt
	python -m pip install -e .

dev:
	$(MAKE) -j2 api ui

api:
	cd backend && python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

ui:
	cd frontend && npm run dev

seed:
	cd backend && python -m app.seed

test:
	cd backend && python -m pytest -q

ml-test:
	python -m pip install -r backend/requirements-ml.txt
