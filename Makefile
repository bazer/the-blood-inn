BLOOD ?= .tools/blood/blood
export BLOOD
PREFIX ?= $(HOME)/.local
.DEFAULT_GOAL := build
.NOTPARALLEL:
.PHONY: setup references build check verify safety compare cli schema handoff storage install uninstall test measure

setup:
	./scripts/toolchain.sh

references:
	./scripts/references.sh

.tools/blood/blood pkg/verify/package.blood: scripts/toolchain.sh
	./scripts/toolchain.sh

check: .tools/blood/blood pkg/verify/package.blood
	$(BLOOD) check inn
	$(CC) -std=c11 -Wall -Wextra -Werror -fsyntax-only src/platform.c src/terminal.c

# Blood owns incremental invalidation. Invalidate the launch target before
# starting a build so a failed compile cannot leave a stale executable.
build: .tools/blood/blood pkg/verify/package.blood
	mkdir -p bin
	rm -f bin/git-blood bin/git-blood.new
	$(BLOOD) build inn.main --dev -o bin/git-blood.new
	mv bin/git-blood.new bin/git-blood

verify: check
	./scripts/verify.sh tests/histories
	python3 scripts/check_tests.py --seeds

safety: build
	python3 tests/safety.py

compare: build references
	python3 tests/compare.py inn cinch blood --histories .tools/history
	./scripts/verify.sh .tools/history

cli: build references
	python3 tests/pools.py
	python3 -m unittest discover -s tests -p 'sync*.py'
	python3 tests/views.py
	python3 tests/maintenance.py inn cinch

install: build
	./scripts/install.sh install "$(DESTDIR)$(PREFIX)"

uninstall:
	./scripts/install.sh uninstall "$(DESTDIR)$(PREFIX)"

schema: build references
	python3 tests/schema.py
	python3 tests/storage_guard.py

handoff: build references
	python3 tests/handoff.py
	python3 tests/handoff_crash.py

storage: schema handoff

.PHONY: formal induction scan rebooking
scan: build
	python3 tests/scan.py

rebooking: build
	python3 tests/rebooking.py

induction: .tools/blood/blood pkg/verify/package.blood
	python3 scripts/selection_proof.py

formal: verify induction
	python3 scripts/probes.py
	python3 scripts/booking_check.py
	python3 scripts/mutations.py

test: formal safety compare scan rebooking cli storage

measure: .tools/blood/blood pkg/verify/package.blood
	python3 scripts/measure.py

.PHONY: benchmark-tools benchmark-report benchmark-check package test-release candidate test-candidate
benchmark-tools:
	./benchmarks/setup.sh

benchmark-report:
	python3 benchmarks/report.py

benchmark-check:
	python3 -m unittest discover -s benchmarks -p 'test_*.py'
	python3 tests/runtime_benchmark.py
	python3 benchmarks/report.py --check
	python3 benchmarks/cost_report.py --check

package: build
	python3 scripts/candidate.py

test-release: package references
	python3 tests/candidate.py

candidate: package
test-candidate: test-release

test: benchmark-check test-release
