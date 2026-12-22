.PHONY: up down logs build test lint analiz veri sh

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f backend

build:
	docker compose build backend

test:
	docker compose exec backend pytest -q

lint:
	docker compose exec backend ruff check .

analiz:
	docker compose exec backend python -m src.akislar.aylik_donem_akisi

veri:
	python src/veri_cek.py

sh:
	docker compose exec backend bash
