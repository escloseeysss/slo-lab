# Checkout on call

Open [Grafana](http://127.0.0.1:3000/d/slo-overview), [Prometheus alerts](http://127.0.0.1:9090/alerts) and [Alertmanager](http://127.0.0.1:9093). The lab routes pages and tickets to local receivers without contacting anyone.

## Burn alerts

Check `curl -fsS http://127.0.0.1:8080/scenario`. In `incident`, every tenth checkout returns 503 after about 80 ms. A healthy `/healthz` alone cannot establish checkout availability.

1. In Prometheus, compare `sum by (code) (rate(http_requests_total{job="checkout"}[1m]))` with `up{job="checkout"}`. Confirm that checkouts still flow and the target is reachable.
2. Check both burn windows in Grafana. A sharp spike can lift the short window while the long one stays below threshold. Capture the start time, affected status codes and both rates.
3. End the injected failure with `make normal`. Confirm that `sum(increase(http_requests_total{job="checkout",code="503"}[1m]))` falls to zero while 200s continue. If errors persist, inspect `docker compose logs --tail=50 checkout`.
4. Watch the page clear as the 5m window cools. The ticket can remain active for up to another 30 minutes after recovery. Alertmanager suppresses that ticket while the page is firing. Prometheus still shows both alerts.

| Alert | Both windows must exceed | Hold | Local route |
| --- | --- | --- | --- |
| CheckoutFastBurn | 14.4× over 1h and 5m | 30s | local-page |
| CheckoutSlowBurn | 6× over 6h and 30m | 2m | local-ticket |

The 99.9% availability objective allows one 5xx per thousand completed checkout requests over 30 days. Burn equals the observed 5xx fraction divided by 0.001. At steady traffic, 14.4× for one hour consumes 2% of a 720-hour budget and 6× for six hours consumes 5%. This lab sends the slower signal to a ticket. Adapt the urgency to actual traffic and response times. See [Google’s SRE Workbook](https://sre.google/workbook/alerting-on-slos/).

Both signals require at least 100 estimated requests over five minutes. Windows use available samples during warm-up. A new stack pages quickly, while a full hour of healthy history can delay the same 10% incident by about nine minutes. The 30d view updates once per minute and reflects only retained samples. Check data coverage before treating it as a monthly result.

## Missing target

`CheckoutDown` pages after 30 seconds if all checkout scrapes fail or the job disappears. Check [scrape errors](http://127.0.0.1:9090/targets), then `docker compose ps checkout` and `curl -fsS http://127.0.0.1:8080/healthz`. If you stopped the container for a drill, run `docker compose start checkout`. Verify that `up{job="checkout"}` returns 1 and request counts increase.

Failed scrapes cannot measure requests that never reached the application. For an external availability objective, also measure attempts at a gateway or probe from outside the service.

## No traffic

- `CheckoutNoTraffic` indicates zero observed throughput over one minute for another minute. Check the scenario. Use `make normal` to resume after `make idle`. An idle target has no measurable request-based availability.
- `CheckoutMetricsMissing` indicates successful scrapes without the initialized 5xx counter for one minute. Check `curl -fsS http://127.0.0.1:8080/metrics` and verify both status counters exist even at zero. Inspect recent instrumentation changes.

Alertmanager inhibits both tickets for the same job while `CheckoutDown` is active. Restore the scrape path first.
