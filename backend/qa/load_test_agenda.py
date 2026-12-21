"""Locust workload for the public schedule API (run only against QA data)."""
import json
import os
from pathlib import Path

from locust import HttpUser, between, events, task


def fail_response(response, message):
    response.failure(message)


@events.quitting.add_listener
def write_summary(environment, **kwargs):
    result_path = os.environ.get("QA_RESULT_PATH")
    if not result_path:
        return

    stats = environment.stats.total
    requests = stats.num_requests
    failures = stats.num_failures
    result = {
        "requests": requests,
        "failures": failures,
        "error_rate_percent": round(failures * 100 / requests, 4) if requests else 100,
        "mean_ms": round(stats.avg_response_time, 2),
        "p95_ms": round(stats.get_response_time_percentile(0.95) or 0, 2),
        "max_ms": round(stats.max_response_time, 2),
    }
    Path(result_path).write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )


class PublicScheduleUser(HttpUser):
    wait_time = between(1, 2)

    def on_start(self):
        self.fetch_public_schedule()

    @task
    def consult_public_schedule(self):
        self.fetch_public_schedule()

    def fetch_public_schedule(self):
        with self.client.get(
            "/api/v1/schedule/public/",
            name="GET /api/v1/schedule/public/",
            timeout=5,
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                fail_response(response, f"Unexpected HTTP {response.status_code}")
                return

            try:
                payload = response.json()
            except ValueError:
                fail_response(response, "Response was not JSON")
                return

            if (
                payload.get("publication", {}).get("status") != "published"
                or not payload.get("sessions")
                or payload.get("total_sessions") != len(payload["sessions"])
            ):
                fail_response(response, "Expected all published sessions in the agenda")
