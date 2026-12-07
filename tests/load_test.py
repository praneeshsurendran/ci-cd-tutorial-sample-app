"""Zero-dependency load / performance test.

A standalone load generator that uses only the Python standard library
(threads + urllib), so it runs anywhere without installing Locust. It
fires a fixed number of requests at a running server using a pool of
concurrent workers and prints throughput, latency percentiles and the
failure rate.

NOTE: the file is deliberately named ``load_test.py`` (not ``test_*.py``)
so ``python -m unittest discover`` does NOT pick it up -- a load test
needs a running server and should not run as part of the normal unit
test suite in CI.

Examples::

    # 500 requests, 20 concurrent, against a local dev server
    python tests/load_test.py --url http://localhost:5000 --requests 500 --concurrency 20

    # against the deployed staging environment
    python tests/load_test.py --url https://your-staging-app.example.com

Exit code is 0 only if every request succeeded and the 95th-percentile
latency stayed under --max-p95-ms (default 1000 ms), so it can gate a
pipeline.
"""

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError

# Paths to exercise, with the status codes considered "healthy" for each.
ENDPOINTS = (
    ('/', (200,)),
    ('/menu', (200, 404)),
)


def _hit(base_url, path, ok_codes, timeout):
    """Perform one request. Returns (elapsed_seconds, ok_boolean)."""
    request = Request(base_url + path, headers={'Accept': 'application/json'})
    start = time.perf_counter()
    try:
        with urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            response.read()
    except HTTPError as error:
        status = error.code
    except (URLError, OSError):
        return time.perf_counter() - start, False
    return time.perf_counter() - start, status in ok_codes


def _percentile(sorted_values, pct):
    if not sorted_values:
        return 0.0
    index = min(len(sorted_values) - 1, int(round((pct / 100.0) * (len(sorted_values) - 1))))
    return sorted_values[index]


def run(base_url, total_requests, concurrency, timeout, max_p95_ms):
    base_url = base_url.rstrip('/')
    # Build the request plan, cycling through the endpoints evenly.
    plan = [ENDPOINTS[i % len(ENDPOINTS)] for i in range(total_requests)]

    latencies = []
    failures = 0

    print('Load test -> %s' % base_url)
    print('  requests=%d concurrency=%d timeout=%ss\n' % (total_requests, concurrency, timeout))

    wall_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [
            pool.submit(_hit, base_url, path, ok_codes, timeout)
            for path, ok_codes in plan
        ]
        for future in futures:
            elapsed, ok = future.result()
            latencies.append(elapsed * 1000.0)  # ms
            if not ok:
                failures += 1
    wall_elapsed = time.perf_counter() - wall_start

    latencies.sort()
    completed = len(latencies)
    rps = completed / wall_elapsed if wall_elapsed > 0 else 0.0
    avg = sum(latencies) / completed if completed else 0.0
    p50 = _percentile(latencies, 50)
    p95 = _percentile(latencies, 95)
    p99 = _percentile(latencies, 99)
    failure_rate = (failures / completed * 100.0) if completed else 100.0

    print('Results')
    print('  total requests : %d' % completed)
    print('  failures       : %d (%.1f%%)' % (failures, failure_rate))
    print('  duration       : %.2fs' % wall_elapsed)
    print('  throughput     : %.1f req/s' % rps)
    print('  latency avg    : %.1f ms' % avg)
    print('  latency p50    : %.1f ms' % p50)
    print('  latency p95    : %.1f ms' % p95)
    print('  latency p99    : %.1f ms' % p99)
    print('  latency max    : %.1f ms' % (latencies[-1] if latencies else 0.0))

    ok = True
    if failures:
        print('\nFAIL: %d request(s) failed.' % failures)
        ok = False
    if p95 > max_p95_ms:
        print('\nFAIL: p95 latency %.1f ms exceeds threshold %.1f ms.' % (p95, max_p95_ms))
        ok = False
    if ok:
        print('\nPASS: all requests healthy and within latency threshold.')
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description='Simple concurrent load test.')
    parser.add_argument('--url', default='http://localhost:5000',
                        help='Base URL of the running server (default: http://localhost:5000)')
    parser.add_argument('--requests', type=int, default=200,
                        help='Total number of requests to send (default: 200)')
    parser.add_argument('--concurrency', type=int, default=10,
                        help='Number of concurrent workers (default: 10)')
    parser.add_argument('--timeout', type=float, default=10.0,
                        help='Per-request timeout in seconds (default: 10)')
    parser.add_argument('--max-p95-ms', type=float, default=1000.0,
                        help='Fail if p95 latency exceeds this (default: 1000 ms)')
    args = parser.parse_args(argv)
    return run(args.url, args.requests, args.concurrency, args.timeout, args.max_p95_ms)


if __name__ == '__main__':
    sys.exit(main())
