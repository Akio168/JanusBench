from locust import HttpUser, constant_throughput, task  # type: ignore[import-not-found]


class Shopper(HttpUser):  # type: ignore[misc]
    wait_time = constant_throughput(2)

    @task
    def work(self) -> None:
        self.client.get("/work")
