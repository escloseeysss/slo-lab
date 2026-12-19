"""Run an outage drill on a fresh local stack. No third-party libraries."""

import argparse
import json
import math
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

GRAFANA = 'http://127.0.0.1:3000'
PROMETHEUS = 'http://127.0.0.1:9090'
APP = 'http://127.0.0.1:8080'
ALERTS = 'http://127.0.0.1:9093/api/v2/alerts'
PROXY = GRAFANA + '/api/datasources/proxy/uid/prometheus'
HTTP = build_opener(ProxyHandler({}))


def fetch(url, method='GET'):
    with HTTP.open(Request(url, method=method), timeout=5) as response:
        return json.load(response)


def wait(label, condition, timeout=90):
    end = time.monotonic() + timeout
    detail = 'condition false'
    while time.monotonic() < end:
        try:
            result = condition()
            if result:
                print(f'PASS  {label}')
                return result
        except (URLError, TimeoutError, ConnectionError) as error:
            detail = str(error)
        time.sleep(2)
    raise RuntimeError(f'{label} timed out after {timeout}s ({detail})')


def samples(expr, base=PROMETHEUS):
    query = urlencode({'query': expr})
    response = fetch(f'{base}/api/v1/query?{query}')
    if response['status'] != 'success':
        raise ValueError(f'Query failed: {expr}')
    return [float(s['value'][1]) for s in response['data']['result']]


def routed_page():
    for alert in fetch(ALERTS):
        labels = alert['labels']
        if (labels.get('alertname') == 'CheckoutFastBurn'
                and labels.get('job') == 'checkout' and labels.get('severity') == 'page'
                and alert['status']['state'] == 'active'
                and any(r['name'] == 'local-page' for r in alert['receivers'])):
            return True
    return False


def check_panels(dashboard):
    checked = 0
    for panel in dashboard['panels']:
        for target in panel['targets']:
            if target['datasource']['uid'] != 'prometheus':
                raise ValueError(f"Unexpected data source in {panel['title']}")
            values = samples(target['expr'], PROXY)
            if not values or not all(map(math.isfinite, values)):
                raise RuntimeError(f"Missing data in {panel['title']}: {target['expr']}")
            checked += 1
    if not checked:
        raise RuntimeError('Empty dashboard')
    print(f"PASS  {checked} live PromQL queries across {len(dashboard['panels'])} panels")


def scenario(name):
    if fetch(f'{APP}/scenario/{name}', 'POST') != {'scenario': name}:
        raise RuntimeError(f'Cannot switch to {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', action='store_true', help='run the CI browser check')
    args = parser.parse_args()
    dashboard = wait('dashboard provisioned', lambda: fetch(
        GRAFANA + '/api/dashboards/uid/slo-overview'))['dashboard']
    wait('checkout target up', lambda: samples('up{job="checkout"}') == [1])
    wait('healthy baseline', lambda: samples(
        'sum(increase(http_requests_total{job="checkout",code="200"}[30s])) > 150'))
    if fetch(APP + '/scenario')['scenario'] != 'normal' or routed_page():
        raise RuntimeError('Start from normal traffic without an active page. See README.')
    try:
        scenario('incident')
        print('Injecting HTTP 503 on every tenth checkout')
        wait('fast burn firing in Prometheus', lambda: samples(
            'ALERTS{job="checkout",alertname="CheckoutFastBurn",alertstate="firing"}'),
            timeout=150)
        wait('Alertmanager routed to local-page', routed_page)
        wait('budget includes failed requests', lambda: samples(
            'job:http_errors:ratio30d{job="checkout"} > 0'))
        check_panels(dashboard)
        if args.capture:
            subprocess.run(['node', 'dashboard.mjs'], cwd=Path(__file__).parent,
                           check=True, timeout=90)
    finally:
        scenario('normal')
    wait('fresh requests succeed with no 503s over 20s', lambda: samples(
        'sum(increase(http_requests_total{job="checkout",code="503"}[20s])) == 0 '
        'and sum(increase(http_requests_total{job="checkout",code="200"}[20s])) > 50'))
    print('Traffic recovered. The page may stay active until the burn windows cool down.')


if __name__ == '__main__':
    main()
