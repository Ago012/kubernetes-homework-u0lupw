import concurrent.futures
import logging
import math
import os
import socket
import sys
import time
from flask import Flask, jsonify, request
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

APP_VERSION = os.getenv("APP_VERSION", "1.0")
MAX_COMPUTE_SECONDS = 15.0

app = Flask(__name__)


def compute_primes(duration_seconds: float) -> tuple[int, float]:
    """Perform a CPU-intensive prime counting loop for the given duration."""
    start = time.perf_counter()
    count = 0
    candidate = 2

    while (time.perf_counter() - start) < duration_seconds:
        is_prime = True
        limit = math.isqrt(candidate)
        for divisor in range(2, limit + 1):
            if candidate % divisor == 0:
                is_prime = False
                break
        if is_prime:
            count += 1
        candidate += 1

    elapsed = round(time.perf_counter() - start, 2)
    return count, elapsed


@app.route("/api/message", methods=["GET"])
def api_message():
    return jsonify(
        {
            "message": "Hello from Python!",
            "application": "Kubernetes homework",
        }
    )


@app.route("/api/info", methods=["GET"])
def api_info():
    return jsonify(
        {
            "hostname": socket.gethostname(),
            "version": APP_VERSION,
        }
    )


@app.route("/api/compute", methods=["GET"])
def api_compute():
    raw_seconds = request.args.get("seconds", default="5")
    try:
        seconds = float(raw_seconds)
    except ValueError:
        return jsonify({"error": "Invalid 'seconds' query parameter"}), 400

    seconds = max(0.1, min(seconds, MAX_COMPUTE_SECONDS))
    result, elapsed = compute_primes(seconds)

    return jsonify(
        {
            "hostname": socket.gethostname(),
            "execution_time": elapsed,
            "calculation": "prime numbers",
            "result": result,
        }
    )


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy"}), 200


def send_compute_request(backend_url: str, duration: float, req_id: int) -> None:
    url = f"{backend_url.rstrip('/')}/api/compute"
    try:
        resp = requests.get(
            url,
            params={"seconds": duration},
            timeout=duration + 20,
            headers={"Connection": "close"},
        )
        if resp.ok:
            data = resp.json()
            logger.info(
                "Request #%d OK (%d) -> host=%s time=%.2fs result=%s",
                req_id,
                resp.status_code,
                data.get("hostname"),
                data.get("execution_time", 0.0),
                data.get("result"),
            )
        else:
            logger.warning(
                "Request #%d HTTP %d: %s", req_id, resp.status_code, resp.text[:200]
            )
    except requests.RequestException as exc:
        logger.error("Request #%d failed: %s", req_id, exc)


def run_load_generator() -> None:
    backend_url = os.environ.get("BACKEND_URL")
    if not backend_url:
        logger.error("BACKEND_URL environment variable is required in load-generator mode.")
        sys.exit(1)

    request_interval = float(os.environ.get("REQUEST_INTERVAL", "1"))
    compute_duration = float(os.environ.get("COMPUTE_DURATION", "5"))
    concurrent_requests = int(os.environ.get("CONCURRENT_REQUESTS", "3"))

    logger.info(
        "Starting load generator: BACKEND_URL=%s, REQUEST_INTERVAL=%ss, "
        "COMPUTE_DURATION=%ss, CONCURRENT_REQUESTS=%d",
        backend_url,
        request_interval,
        compute_duration,
        concurrent_requests,
    )

    batch = 0
    while True:
        batch += 1
        logger.info("Starting batch #%d (%d concurrent requests)", batch, concurrent_requests)
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrent_requests) as executor:
            futures = [
                executor.submit(send_compute_request, backend_url, compute_duration, i + 1)
                for i in range(concurrent_requests)
            ]
            concurrent.futures.wait(futures)

        logger.info("Batch #%d finished. Sleeping %.2fs...", batch, request_interval)
        time.sleep(max(0.0, request_interval))


if __name__ == "__main__":
    mode = os.getenv("APP_MODE", "server").strip().lower()
    if mode == "load-generator":
        run_load_generator()
    elif mode == "server":
        app.run(host="0.0.0.0", port=5000, threaded=True)
    else:
        logger.error("Unknown APP_MODE '%s'. Expected 'server' or 'load-generator'.", mode)
        sys.exit(1)
