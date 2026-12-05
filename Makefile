.PHONY: run local test bench docker-test clean

IMAGE := yubi-bond-engine

# ONE COMMAND: build the container and run the full end-to-end demo (< 1 min).
run:
	docker build -t $(IMAGE) .
	docker run --rm $(IMAGE)

# Same thing without Docker (Python 3.12, no packages to install).
local:
	PYTHONPATH=src python3 -m bondengine demo

test:
	PYTHONPATH=src python3 -m unittest discover -s tests -v

docker-test:
	docker build -t $(IMAGE) .
	docker run --rm $(IMAGE) python -m unittest discover -s tests

bench:
	PYTHONPATH=src python3 -m bondengine bench -n 50000

clean:
	rm -rf out __pycache__ src/bondengine/__pycache__ tests/__pycache__
