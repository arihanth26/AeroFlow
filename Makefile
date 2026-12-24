PY ?= python
CONFIG ?= configs/full.yaml
RUN ?= full
R = $(PY) -m aeroflow run --config $(CONFIG)
.PHONY: setup data features train graph queue simulate evaluate test lint fixture reproduce status resume site website publish
setup:     ; $(PY) -m pip install -r requirements.txt
data:      ; $(R) --stages data
features:  ; $(R) --stages panel weather
graph:     ; $(R) --stages network
train:     ; $(R) --stages tabular gnn
queue:     ; $(R) --stages queue_check
simulate:  ; $(R) --stages recovery
evaluate:  ; $(R) --stages select final
reproduce resume: ; $(R)
site:      ; $(PY) scripts/export_site.py --run-id $(RUN) && $(PY) scripts/build_docs.py
website:   ; cd web && npm ci && npm test && npm run build
publish:   ; bash scripts/publish_site.sh
fixture:   ; $(PY) -m aeroflow run --config configs/fixture.yaml
status:    ; $(PY) -m aeroflow status --run-id $(RUN)
test:      ; $(PY) -m pytest -q
lint:      ; ruff check aeroflow tests
