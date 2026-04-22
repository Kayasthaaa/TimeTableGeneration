from django.apps import AppConfig


class SchedulerConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'scheduler'

    def ready(self):
        # Import signals when Django starts so audit logging hooks are active.
        import scheduler.signals  # noqa: F401
