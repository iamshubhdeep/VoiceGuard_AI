.PHONY: run build test demo benchmark
run: build
	docker run --rm voiceguard-ai:0.7.0
build:
	docker build -t voiceguard-ai:0.7.0 .
test:
	python -m pytest -q
demo:
	python -m src.release_demo
benchmark:
	python -m benchmarks.throughput --count 100000 --workers 2 --progress --output runtime/final_daily.json
