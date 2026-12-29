from django.apps import AppConfig
from django.core.signals import got_request_exception


class ActivityConfig(AppConfig):
    name = "activity"
    verbose_name = "Site activity"

    def ready(self):
        from .site_errors import log_error

        got_request_exception.connect(log_error, dispatch_uid="activity.log_error")
