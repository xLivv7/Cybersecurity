"""Permanent audit records; no dependency on accounts or canary retention."""

from datetime import UTC

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

from .catalog import Action, ActorKind, IPStatus, Reason, Result, Scope
from .validation import validate_labels, validate_metadata


def current_time():
    return timezone.now()


class ImmutableAuditError(ValidationError):
    def __init__(self):
        super().__init__(
            "Dziennik pozwala wyłącznie dopisywać wpisy.", code="audit_immutable"
        )


class AuditQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableAuditError()

    def delete(self):
        raise ImmutableAuditError()

    def _raw_delete(self, using):
        raise ImmutableAuditError()

    def bulk_update(self, objs, fields, batch_size=None):
        raise ImmutableAuditError()

    def bulk_create(
        self,
        objs,
        batch_size=None,
        ignore_conflicts=False,
        update_conflicts=False,
        update_fields=None,
        unique_fields=None,
    ):
        if ignore_conflicts or update_conflicts:
            raise ImmutableAuditError()
        objs = list(objs)
        for obj in objs:
            if obj.pk is not None or not obj._state.adding:
                raise ImmutableAuditError()
            obj.full_clean()
        from .checkpoints import require_writable

        with transaction.atomic():
            require_writable()
            return super().bulk_create(objs, batch_size=batch_size)


class AuditEvent(models.Model):
    occurred_at = models.DateTimeField(default=current_time, editable=False)
    action = models.CharField(max_length=32, choices=Action.choices)
    result = models.CharField(max_length=7, choices=Result.choices)
    reason = models.CharField(max_length=32, choices=Reason.choices)
    actor_kind = models.CharField(max_length=9, choices=ActorKind.choices)
    # Immutable identity snapshots, not FKs: even a hard deletion cannot cascade.
    actor_id = models.PositiveBigIntegerField(null=True, blank=True)
    actor_label = models.CharField(max_length=150, blank=True, default="")
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    target_label = models.CharField(max_length=150, blank=True, default="")
    identity_key = models.CharField(
        max_length=64,
        blank=True,
        default="",
        validators=[RegexValidator(r"\A[0-9a-f]{64}\Z", "Nieprawidłowa korelacja.")],
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True, unpack_ipv4=True)
    ip_status = models.CharField(max_length=7, choices=IPStatus.choices)
    scope = models.CharField(
        max_length=7, choices=Scope.choices, blank=True, default=""
    )
    metadata = models.JSONField(default=dict, blank=True)
    objects = AuditQuerySet.as_manager()

    class Meta:
        ordering = ["-occurred_at", "-id"]
        base_manager_name = "objects"
        default_manager_name = "objects"
        indexes = [
            models.Index(fields=["occurred_at", "id"], name="audit_time_id"),
            models.Index(fields=["actor_id", "occurred_at"], name="audit_actor_time"),
            models.Index(fields=["target_id", "occurred_at"], name="audit_target_time"),
            models.Index(
                fields=["action", "identity_key", "occurred_at"],
                name="audit_detection_time",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(action__in=Action.values), name="audit_action"
            ),
            models.CheckConstraint(
                condition=Q(result__in=Result.values), name="audit_result"
            ),
            models.CheckConstraint(
                condition=Q(reason__in=Reason.values), name="audit_reason"
            ),
            models.CheckConstraint(
                condition=Q(scope__in=Scope.values), name="audit_scope"
            ),
            models.CheckConstraint(
                condition=(
                    Q(actor_kind=ActorKind.USER, actor_id__gt=0, actor_id__isnull=False)
                    & ~Q(actor_label="")
                    | Q(actor_kind=ActorKind.ANONYMOUS, actor_id=None, actor_label="")
                    | Q(actor_kind=ActorKind.SYSTEM, actor_id=None) & ~Q(actor_label="")
                ),
                name="audit_actor_identity",
            ),
            models.CheckConstraint(
                condition=Q(target_id=None, target_label="")
                | Q(target_id__gt=0, target_id__isnull=False) & ~Q(target_label=""),
                name="audit_target_identity",
            ),
            models.CheckConstraint(
                condition=Q(ip_status=IPStatus.KNOWN, ip_address__isnull=False)
                | Q(
                    ip_status__in=[IPStatus.MISSING, IPStatus.INVALID, IPStatus.LOCAL],
                    ip_address=None,
                ),
                name="audit_ip_status",
            ),
        ]

    @property
    def description(self):
        return f"{self.get_action_display()}: {self.get_reason_display()}"

    def clean(self):
        super().clean()
        if not self.occurred_at or timezone.is_naive(self.occurred_at):
            raise ValidationError({"occurred_at": "Czas audytu musi mieć strefę."})
        self.occurred_at = self.occurred_at.astimezone(UTC)
        if not isinstance(self.metadata, dict):
            raise ValidationError({"metadata": "Metadane muszą być obiektem."})
        validate_metadata(self.action, self.metadata)
        validate_labels(self)

    def save(self, *args, **kwargs):
        if (
            self.pk is not None
            or not self._state.adding
            or kwargs.get("force_update")
            or kwargs.get("update_fields") is not None
        ):
            raise ImmutableAuditError()
        self.full_clean()
        kwargs["force_insert"] = True
        from .checkpoints import require_writable

        with transaction.atomic():
            require_writable()
            return super().save(*args, **kwargs)

    def delete(self, using=None, keep_parents=False):
        raise ImmutableAuditError()


class AuditCheckpoint(models.Model):
    """Operational recovery state, never part of immutable event content."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    confirmed = models.JSONField(default=dict)
    pending = models.JSONField(null=True, default=None)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="audit_single_checkpoint")
        ]


class DetectionRule(models.TextChoices):
    LOGIN_FAILURES = "login_failures", "Błędne logowania"
    PASSWORD_FAILURES = "password_failures", "Nieudane zmiany hasła"


class DetectionState(models.Model):
    """Mutable per-rule/identity state, serialized by the outer SQLite lock."""

    rule = models.CharField(max_length=32, choices=DetectionRule.choices)
    subject_key = models.CharField(max_length=72)
    active = models.BooleanField(default=False)
    last_event_id = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["rule", "subject_key"], name="audit_detection_subject"
            ),
            models.CheckConstraint(
                condition=Q(rule__in=DetectionRule.values), name="audit_detection_rule"
            ),
        ]


class SecurityAlert(models.Model):
    """Immutable link between a threshold event and its audited notification."""

    rule = models.CharField(max_length=32, choices=DetectionRule.choices)
    source_event = models.OneToOneField(
        AuditEvent, on_delete=models.PROTECT, related_name="triggered_alert"
    )
    audit_event = models.OneToOneField(
        AuditEvent, on_delete=models.PROTECT, related_name="security_alert"
    )
    count = models.PositiveIntegerField()
    window_seconds = models.PositiveSmallIntegerField()
    first_at = models.DateTimeField()
    last_at = models.DateTimeField()
    objects = AuditQuerySet.as_manager()

    class Meta:
        ordering = ["-last_at", "-id"]
        base_manager_name = "objects"
        default_manager_name = "objects"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    rule=DetectionRule.LOGIN_FAILURES, count__gte=5, window_seconds=300
                )
                | Q(
                    rule=DetectionRule.PASSWORD_FAILURES,
                    count__gte=3,
                    window_seconds=600,
                ),
                name="audit_alert_rule_threshold",
            ),
            models.CheckConstraint(
                condition=Q(first_at__lte=models.F("last_at")),
                name="audit_alert_window",
            ),
            models.CheckConstraint(
                condition=Q(source_event_id__lt=models.F("audit_event_id")),
                name="audit_alert_after_source",
            ),
        ]

    def clean(self):
        super().clean()
        if (
            not self.first_at
            or not self.last_at
            or timezone.is_naive(self.first_at)
            or timezone.is_naive(self.last_at)
        ):
            raise ValidationError("Nieprawidłowy czas alertu.")
        source, audit = self.source_event, self.audit_event
        expected = {
            "rule": self.rule,
            "count": self.count,
            "window_seconds": self.window_seconds,
            "first_at": self.first_at.astimezone(UTC).isoformat(),
            "last_at": self.last_at.astimezone(UTC).isoformat(),
            "source_event_id": source.pk,
        }
        if (
            audit.action != Action.ALERT
            or audit.result != Result.SUCCESS
            or audit.reason != Reason.THRESHOLD
            or audit.metadata != expected
            or source.result != Result.FAILURE
            or self.last_at != source.occurred_at
        ):
            raise ValidationError("Nieprawidłowe powiązanie alertu.")

    def save(self, *args, **kwargs):
        if (
            self.pk is not None
            or not self._state.adding
            or kwargs.get("force_update")
            or kwargs.get("update_fields") is not None
        ):
            raise ImmutableAuditError()
        self.full_clean()
        from .checkpoints import require_writable

        with transaction.atomic():
            require_writable()
            kwargs["force_insert"] = True
            return super().save(*args, **kwargs)

    def delete(self, using=None, keep_parents=False):
        raise ImmutableAuditError()
