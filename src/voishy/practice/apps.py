from django.apps import AppConfig
from django.conf import settings

from voishy.practice.limits import Limiter
from voishy.practice.remote import RemoteScorer


class PracticeConfig(AppConfig):
    name = "voishy.practice"

    def ready(self) -> None:
        allowed = settings.VOISHY
        self.limiter = Limiter(allowed["per_minute"], allowed["per_day"], allowed["total_per_day"])
        self.scorer = RemoteScorer(settings.SCORER_URL)
