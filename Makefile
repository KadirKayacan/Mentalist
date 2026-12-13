.PHONY: test lint type check build selftest docs docs-build homebrew clean

test:
	python3 -m unittest discover -s tests -v

lint:
	python3 -m ruff check .

type:
	python3 -m mypy mentalist

check: lint type test

build:
	python3 -m pip wheel . --no-deps -w dist

selftest:
	python3 -m mentalist --selftest

docs:
	python3 -m mkdocs serve

docs-build:
	python3 -m mkdocs build --strict

homebrew:
	python3 -m mentalist.homebrew --latest --output packaging/homebrew/mentalist.rb

clean:
	rm -rf build dist *.egg-info __pycache__ mentalist/__pycache__ tests/__pycache__
