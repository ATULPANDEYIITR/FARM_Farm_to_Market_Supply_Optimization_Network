.PHONY: run check optimize test build clean

run:
	python3 main.py serve

check:
	python3 main.py check

optimize:
	python3 main.py optimize

test:
	python3 -m unittest discover -v

build:
	cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
	cmake --build build --parallel
	ctest --test-dir build --output-on-failure

clean:
	rm -rf build __pycache__ farm_market/__pycache__ tests/__pycache__
