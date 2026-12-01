.PHONY: test lint format stage deploy clean

test:
	pytest

lint:
	ruff check .
	ruff format --check .

format:
	ruff check --fix .
	ruff format .

stage:
	rm -rf build/deploy
	mkdir -p build/deploy/packages/bot/webhook build/deploy/packages/bot/transcribe
	cp project.yml build/deploy/
	cp functions/webhook/__main__.py build/deploy/packages/bot/webhook/
	cp functions/transcribe/__main__.py build/deploy/packages/bot/transcribe/
	cp functions/transcribe/build.sh requirements.txt build/deploy/packages/bot/transcribe/
	cp -r voice_transcript build/deploy/packages/bot/webhook/
	cp -r voice_transcript build/deploy/packages/bot/transcribe/
	find build/deploy -type d -name __pycache__ -prune -exec rm -rf {} +

deploy: stage
	@test -f .env || { echo ".env is missing: copy .env.example to .env and fill it"; exit 1; }
	cp .env build/deploy/.env
	doctl serverless deploy build/deploy --remote-build

clean:
	rm -rf build function.zip
