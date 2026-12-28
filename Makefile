.PHONY: help start start-steam steam-option setup hooks config check test lint build build-win docker-up docker-down clean

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-14s %s\n", $$1, $$2}'

start: ## Launch Warband-Together via Proton 9.0 / GE
	./start-coop.sh

start-steam: ## Trigger Steam Play (requires Launch Option from `make steam-option`)
	steam steam://rungameid/48700 >/dev/null 2>&1 &

steam-option: ## Print the Steam Launch Option line for Warband (AppID 48700)
	@echo "$(CURDIR)/tools/linux/steam-launch-wrapper.sh %command%"

setup: ## Verify/setup CoopCampaign for Linux Proton GE (dry-run)
	./start-coop.sh --setup --dry-run

hooks: ## Enable strict repository git hooks (.githooks)
	./tools/install_hooks.sh

config: ## Regenerate Lua config & sync JSON configs to golauncher/config
	python3 -B tools/generate_config.py

check: ## Run all fast config, limit, version, hygiene, and commit checks
	python3 -B tools/generate_config.py --check
	python3 -B tools/check_file_limits.py
	python3 -B tools/check_versions.py
	python3 -B tools/check_repo_hygiene.py
	python3 -B tools/check_commits.py --self-test

lint: ## Run gofmt, go vet, luac -p, shellcheck, and actionlint
	cd golauncher && test -z "$$(gofmt -l .)" && go vet -unsafeptr=false ./...
	luac -p module_files/lua/main.lua module_files/lua/coop/*.lua
	@for f in start-coop.sh .githooks/* tools/install_hooks.sh tools/linux/*.sh deploy/linux-server/*.sh; do bash -n "$$f" && shellcheck "$$f"; done
	actionlint

test: ## Run Go and Python verification suites
	cd golauncher && go test -vet=off -count=1 ./...
	python3 -B tools/test_connection_metrics.py

build: ## Build Linux launcher/headless binary
	mkdir -p dist
	cd golauncher && CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o ../dist/CoopCampaignLauncher-linux-amd64 .

build-win: ## Cross-compile public Windows launcher
	mkdir -p dist
	cd golauncher && CGO_ENABLED=0 GOOS=windows GOARCH=amd64 go build -trimpath -ldflags="-H=windowsgui" -o ../dist/CoopCampaignLauncher.exe .

docker-up: ## Start headless Linux dedicated server via Docker Compose
	docker compose -f deploy/linux-server/docker-compose.yml up -d --build

docker-down: ## Gracefully stop headless Linux dedicated server
	docker compose -f deploy/linux-server/docker-compose.yml down --timeout 30

clean: ## Remove local build/dist artifacts
	rm -rf dist build
