from django.contrib import admin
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


@admin.register(Lecturer)
class LecturerAdmin(admin.ModelAdmin):
    list_display = ('lecturer_name', 'staff_id', 'department', 'status')
    search_fields = ('lecturer_name', 'staff_id', 'department')


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ('room_name', 'room_code', 'capacity', 'room_type', 'status')
    search_fields = ('room_name', 'room_code', 'building')


@admin.register(StudentGroup)
class StudentGroupAdmin(admin.ModelAdmin):
    list_display = ('group_name', 'level', 'department', 'size', 'academic_year')
    search_fields = ('group_name', 'department', 'level')


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('course_code', 'course_title', 'lecturer', 'student_group', 'sessions_per_week')
    search_fields = ('course_code', 'course_title')
    list_filter = ('preferred_room_type',)


@admin.register(Timeslot)
class TimeslotAdmin(admin.ModelAdmin):
    list_display = ('day', 'start_time', 'end_time', 'slot_label', 'status')
    list_filter = ('day', 'status')


@admin.register(LecturerAvailability)
class LecturerAvailabilityAdmin(admin.ModelAdmin):
    list_display = ('lecturer', 'timeslot', 'availability_status')
    list_filter = ('availability_status',)


@admin.register(Rule)
class RuleAdmin(admin.ModelAdmin):
    list_display = ('rule_name', 'rule_type', 'weight', 'active_status')
    list_filter = ('rule_type', 'active_status')


@admin.register(GenerationRun)
class GenerationRunAdmin(admin.ModelAdmin):
    list_display = (
        'run_name',
        'created_at',
        'run_status',
        'total_entries',
        'total_conflicts',
        'unscheduled_sessions',
        'is_active',
    )
    list_filter = ('run_status', 'is_active', 'created_at')
    search_fields = ('run_name',)


@admin.register(TimetableEntry)
class TimetableEntryAdmin(admin.ModelAdmin):
    list_display = (
        'course',
        'lecturer',
        'room',
        'student_group',
        'timeslot',
        'generation_status',
        'entry_source',
        'generation_run',
    )
    list_filter = ('generation_status', 'entry_source', 'timeslot__day', 'generation_run')
    search_fields = ('course__course_code', 'course__course_title', 'lecturer__lecturer_name')


@admin.register(Conflict)
class ConflictAdmin(admin.ModelAdmin):
    list_display = (
        'conflict_type',
        'severity',
        'status',
        'generation_run',
        'timetable_entry',
        'detected_at',
    )
    list_filter = ('conflict_type', 'severity', 'status', 'generation_run')
    search_fields = ('conflict_type', 'description')


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'actor', 'action', 'model_name', 'object_repr', 'ip_address')
    list_filter = ('action', 'model_name', 'created_at')
    search_fields = ('object_repr', 'description', 'actor__username')
    readonly_fields = (
        'created_at',
        'actor',
        'action',
        'model_name',
        'object_id',
        'object_repr',
        'description',
        'ip_address',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
