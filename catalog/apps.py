from django.apps import AppConfig
from django.core.signals import got_request_exception


class CatalogConfig(AppConfig):
    name = "catalog"
    verbose_name = "GraviTrax catalog"

    def ready(self):
        from .site_errors import log_error

        got_request_exception.connect(log_error, dispatch_uid="catalog.log_error")
