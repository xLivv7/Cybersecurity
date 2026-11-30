from django.apps import AppConfig


class SecurityConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.security"
    verbose_name = "Bezpieczeństwo"

    def ready(self):
        # This guard also runs when somebody removes AuditConfig from INSTALLED_APPS.
        from apps.audit.configuration import validate_runtime

        validate_runtime()
