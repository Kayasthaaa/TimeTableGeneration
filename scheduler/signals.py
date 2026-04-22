from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .middleware import get_current_ip_address, get_current_user
from .models import (
    AuditLog,
    Conflict,
    Course,
    GenerationRun,
    Lecturer,
    LecturerAvailability,
    Room,
    Rule,
    StudentGroup,
    TimetableEntry,
    Timeslot,
)


AUDITED_MODELS = (
    Lecturer,
    Room,
    StudentGroup,
    Course,
    Timeslot,
    LecturerAvailability,
    Rule,
    GenerationRun,
    TimetableEntry,
    Conflict,
    get_user_model(),
)


def create_audit_record(action, instance=None, description=''):
    """Create a single audit row while avoiding recursion on AuditLog itself."""
    if instance is not None and isinstance(instance, AuditLog):
        return

    actor = get_current_user()
    ip_address = get_current_ip_address()

    AuditLog.objects.create(
        actor=actor if getattr(actor, 'is_authenticated', False) else None,
        action=action,
        model_name=instance.__class__.__name__ if instance is not None else '',
        object_id=str(getattr(instance, 'pk', '')) if instance is not None else '',
        object_repr=str(instance)[:255] if instance is not None else '',
        description=description or '',
        ip_address=ip_address,
    )


@receiver(post_save)
def audit_create_update(sender, instance, created, **kwargs):
    """Audit normal model creation and update events for selected models."""
    if sender not in AUDITED_MODELS or isinstance(instance, AuditLog):
        return

    action = 'Create' if created else 'Update'
    description = f"{sender.__name__} record was {'created' if created else 'updated'}."
    create_audit_record(action=action, instance=instance, description=description)


@receiver(post_delete)
def audit_delete(sender, instance, **kwargs):
    """Audit deletions for selected models."""
    if sender not in AUDITED_MODELS or isinstance(instance, AuditLog):
        return

    description = f"{sender.__name__} record was deleted."
    create_audit_record(action='Delete', instance=instance, description=description)


@receiver(user_logged_in)
def audit_login(sender, request, user, **kwargs):
    """Capture successful user logins."""
    AuditLog.objects.create(
        actor=user,
        action='Login',
        model_name='User',
        object_id=str(user.pk),
        object_repr=user.get_username(),
        description='User signed in successfully.',
        ip_address=request.META.get('REMOTE_ADDR'),
    )


@receiver(user_logged_out)
def audit_logout(sender, request, user, **kwargs):
    """Capture user logout events."""
    if not user:
        return

    AuditLog.objects.create(
        actor=user,
        action='Logout',
        model_name='User',
        object_id=str(user.pk),
        object_repr=user.get_username(),
        description='User signed out of the system.',
        ip_address=request.META.get('REMOTE_ADDR') if request else None,
    )
