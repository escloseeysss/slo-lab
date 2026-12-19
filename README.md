![SLO Lab](assets/cover.svg)

[![CI](https://github.com/escloseeysss/slo-lab/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/escloseeysss/slo-lab/actions/workflows/ci.yml)

A checkout API returns HTTP 503 on every tenth request while its health endpoint stays green. Follow the failure through Prometheus, Alertmanager and Grafana, then verify that new requests succeed again.

[![Grafana during the injected checkout failure, with healthy scrapes and an active alert](assets/incident.png)](assets/incident.png)

*Captured in [CI](https://github.com/escloseeysss/slo-lab/actions/runs/50479681254) on a fresh stack. The burn curves overlap until the windows have different histories. A negative budget means the observed errors already exceed the allowance for the available requests.*

## Run the drill

Use Docker Compose v2 or newer, Make, Python 3.11+ and curl. Start with fresh volumes for the automated drill.

```sh
make test     # service tests, Prometheus rules and Alertmanager routes
make demo     # bring up the stack, inject failures, verify recovery
```

Open [Grafana](http://127.0.0.1:3000/d/slo-overview/checkout-availability-slo?from=now-5m&to=now), [Prometheus alerts](http://127.0.0.1:9090/alerts) and [Alertmanager](http://127.0.0.1:9093). The app serves traffic on port 8080. All four ports bind to loopback. Grafana allows anonymous viewing. Alertmanager routes to local receivers with no external notifications.

The [drill](tests/drill.py) waits for a healthy baseline, injects a sustained 10% error rate, checks that a page reaches the right receiver and executes every dashboard query through Grafana. It restores normal traffic even if an assertion fails. It then verifies that fresh requests succeed with zero new 503s over a 20-second window.

## Read the signals

The objective is **99.9% of completed checkout requests without a 5xx over 30 days**. A burn rate of 1× spends the budget exactly on pace. The injected failure would consume it at 100× if sustained.

| Signal | Trigger | Route |
| --- | --- | --- |
| Fast burn | 5m and 1h above 14.4× for 30s | Page |
| Slow burn | 30m and 6h above 6× for 2m | Ticket, inhibited by fast burn |
| Target lost | All scrapes fail or the job disappears for 30s | Page |
| Traffic or metrics missing | Request counters stall or the 5xx series disappears | Ticket, inhibited by target loss |

The [rules](prometheus/rules.yml) weight each instance by traffic and require at least 100 estimated requests in five minutes before a burn alert. An idle service has no request-based SLI. The dashboard uses available history during warm-up. Retention is capped at 31 days or 1 GB, whichever comes first.

## Investigate by hand

Use `make up`, then `make incident`, `make idle` or `make normal` to change the traffic generator. For a scrape outage, stop only the checkout container with `docker compose stop checkout` and restore it with `docker compose start checkout`.

A page can stay active after traffic recovers. The [runbook](docs/runbook.md) explains why and how to distinguish a failing service from missing telemetry. A long healthy history can delay a page beyond the automated drill’s timeout.

`make down` stops the lab and retains samples. To start over, `docker compose down --volumes` deletes this Compose project’s stored metrics, alerts and Grafana data.
