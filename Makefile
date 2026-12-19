COMPOSE ?= docker compose
PYTHON ?= python3
APP = http://127.0.0.1:8080

.PHONY: up down test demo incident normal idle drill
up:
	$(COMPOSE) up --build -d

down:
	$(COMPOSE) down

test:
	$(PYTHON) -m unittest discover -s service -v
	$(COMPOSE) config --quiet
	$(COMPOSE) run --rm --no-deps --entrypoint /bin/promtool prometheus check config /etc/prometheus/prometheus.yml
	$(COMPOSE) run --rm --no-deps -w /etc/prometheus --entrypoint /bin/promtool prometheus test rules tests.yml
	$(COMPOSE) run --rm --no-deps --entrypoint /bin/amtool alertmanager check-config /etc/alertmanager/alertmanager.yml
	$(COMPOSE) run --rm --no-deps --entrypoint /bin/amtool alertmanager config routes test --config.file=/etc/alertmanager/alertmanager.yml job=checkout severity=page alertname=CheckoutFastBurn --verify.receivers=local-page
	$(COMPOSE) run --rm --no-deps --entrypoint /bin/amtool alertmanager config routes test --config.file=/etc/alertmanager/alertmanager.yml job=checkout severity=ticket alertname=CheckoutSlowBurn --verify.receivers=local-ticket

normal incident idle:
	curl --fail --silent --show-error -X POST $(APP)/scenario/$@
	@echo

drill:
	$(PYTHON) -u tests/drill.py

demo: up
	$(MAKE) drill
