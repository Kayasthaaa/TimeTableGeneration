from django.conf import settings
from django.db import models


class Lecturer(models.Model):
    # Store the lecturer's full display name.
    lecturer_name = models.CharField(max_length=100)
    # Keep a unique staff identifier for matching and reporting.
    staff_id = models.CharField(max_length=30, unique=True)
    # Record the academic or administrative department.
    department = models.CharField(max_length=100)
    # Optional contact email for notifications or audit tracing.
    email = models.EmailField(blank=True, null=True)
    # Optional phone number for administrative use.
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    # Control whether the lecturer can be actively used in scheduling.
    status = models.CharField(
        max_length=20,
        choices=[('Active', 'Active'), ('Inactive', 'Inactive')],
        default='Active',
    )

    def __str__(self):
        return f"{self.lecturer_name} ({self.staff_id})"


class Room(models.Model):
    # Human-friendly room name shown in the UI.
    room_name = models.CharField(max_length=100)
    # Unique room code used for reporting and data integrity.
    room_code = models.CharField(max_length=30, unique=True)
    # Maximum number of students that the room can safely contain.
    capacity = models.PositiveIntegerField()
    # Capture the type of teaching space so the generator can match it to the course.
    room_type = models.CharField(
        max_length=50,
        choices=[
            ('Lecture Hall', 'Lecture Hall'),
            ('Classroom', 'Classroom'),
            ('Laboratory', 'Laboratory'),
            ('Seminar Room', 'Seminar Room'),
        ],
        default='Classroom',
    )
    # Optional building field to support multi-building institutions.
    building = models.CharField(max_length=100, blank=True, null=True)
    # Decide whether the room should be considered during scheduling.
    status = models.CharField(
        max_length=20,
        choices=[('Available', 'Available'), ('Unavailable', 'Unavailable')],
        default='Available',
    )

    def __str__(self):
        return f"{self.room_name} ({self.room_code})"


class StudentGroup(models.Model):
    # Store the group or cohort name displayed on the timetable.
    group_name = models.CharField(max_length=100)
    # Record the academic level for reporting and filtering.
    level = models.CharField(max_length=50)
    # Identify which department owns the group.
    department = models.CharField(max_length=100)
    # Track the number of students to support capacity checks.
    size = models.PositiveIntegerField()
    # Keep the academic year for traceability.
    academic_year = models.CharField(max_length=30)

    def __str__(self):
        return self.group_name


class Course(models.Model):
    # Unique course code used in reports and timetable tables.
    course_code = models.CharField(max_length=30, unique=True)
    # Descriptive course title shown to the user.
    course_title = models.CharField(max_length=150)
    # Record the official credit weighting.
    credit_hours = models.PositiveIntegerField(default=3)
    # Define how many sessions must be scheduled each week.
    sessions_per_week = models.PositiveIntegerField(default=1)
    # Link the course to the lecturer who teaches it.
    lecturer = models.ForeignKey(Lecturer, on_delete=models.CASCADE)
    # Link the course to the affected student group.
    student_group = models.ForeignKey(StudentGroup, on_delete=models.CASCADE)
    # Store the preferred room type used in soft-constraint scoring.
    preferred_room_type = models.CharField(
        max_length=50,
        choices=[
            ('Lecture Hall', 'Lecture Hall'),
            ('Classroom', 'Classroom'),
            ('Laboratory', 'Laboratory'),
            ('Seminar Room', 'Seminar Room'),
        ],
        default='Classroom',
    )
    # Define the notional duration of the session in hours.
    session_duration = models.PositiveIntegerField(default=2)

    def __str__(self):
        return f"{self.course_code} - {self.course_title}"


class Timeslot(models.Model):
    DAY_CHOICES = [
        ('Monday', 'Monday'),
        ('Tuesday', 'Tuesday'),
        ('Wednesday', 'Wednesday'),
        ('Thursday', 'Thursday'),
        ('Friday', 'Friday'),
    ]

    # Store the day name used by the generator and reports.
    day = models.CharField(max_length=20, choices=DAY_CHOICES)
    # Record when the slot starts.
    start_time = models.TimeField()
    # Record when the slot ends.
    end_time = models.TimeField()
    # Optional label such as "Morning Block".
    slot_label = models.CharField(max_length=50, blank=True, null=True)
    # Allow administrators to disable a timeslot without deleting it.
    status = models.CharField(
        max_length=20,
        choices=[('Active', 'Active'), ('Inactive', 'Inactive')],
        default='Active',
    )

    class Meta:
        unique_together = ('day', 'start_time', 'end_time')
        ordering = ['day', 'start_time']

    def __str__(self):
        return f"{self.day} {self.start_time} - {self.end_time}"


class LecturerAvailability(models.Model):
    # Specify which lecturer the availability rule belongs to.
    lecturer = models.ForeignKey(Lecturer, on_delete=models.CASCADE)
    # Specify which timeslot the availability record refers to.
    timeslot = models.ForeignKey(Timeslot, on_delete=models.CASCADE)
    # True means the lecturer is available; False means unavailable.
    availability_status = models.BooleanField(default=True)

    class Meta:
        unique_together = ('lecturer', 'timeslot')

    def __str__(self):
        status = 'Available' if self.availability_status else 'Unavailable'
        return f"{self.lecturer.lecturer_name} - {self.timeslot} - {status}"


class Rule(models.Model):
    RULE_TYPE_CHOICES = [
        ('Hard', 'Hard'),
        ('Soft', 'Soft'),
    ]

    # Store the rule label shown in the rules table.
    rule_name = models.CharField(max_length=100)
    # Mark whether the rule is hard or soft.
    rule_type = models.CharField(max_length=10, choices=RULE_TYPE_CHOICES)
    # Explain the purpose of the rule for transparency.
    description = models.TextField()
    # Hold the penalty weight for soft constraints.
    weight = models.PositiveIntegerField(default=0)
    # Allow a rule to be switched on or off.
    active_status = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.rule_name} ({self.rule_type})"


class GenerationRun(models.Model):
    STATUS_CHOICES = [
        ('Draft', 'Draft'),
        ('Valid', 'Valid'),
        ('Blocked', 'Blocked/Invalid'),
    ]

    # Name the generation batch so the history is easy to read.
    run_name = models.CharField(max_length=120)
    # Timestamp when the run was created.
    created_at = models.DateTimeField(auto_now_add=True)
    # Optional note explaining whether the run was automatic or manual.
    notes = models.TextField(blank=True, null=True)
    # Store whether the run is still being evaluated, valid, or blocked by hard conflicts.
    run_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Draft')
    # Store the current number of timetable entries in this run.
    total_entries = models.PositiveIntegerField(default=0)
    # Store the total number of detected conflicts in this run.
    total_conflicts = models.PositiveIntegerField(default=0)
    # Store how many sessions could not be placed by the generator.
    unscheduled_sessions = models.PositiveIntegerField(default=0)
    # Flag which run is currently active in the interface.
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.run_name} ({self.created_at.strftime('%Y-%m-%d %H:%M')})"


class TimetableEntry(models.Model):
    SOURCE_CHOICES = [
        ('Automatic', 'Automatic'),
        ('Manual', 'Manual'),
    ]

    # Tie each entry to the generation or manual run in which it belongs.
    generation_run = models.ForeignKey(
        GenerationRun,
        on_delete=models.CASCADE,
        related_name='timetable_entries',
        null=True,
        blank=True,
    )
    # Link the scheduled entry to the course being taught.
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    # Redundantly store the lecturer for faster clash detection and clearer history.
    lecturer = models.ForeignKey(Lecturer, on_delete=models.CASCADE)
    # Store the allocated room.
    room = models.ForeignKey(Room, on_delete=models.CASCADE)
    # Store the affected student group.
    student_group = models.ForeignKey(StudentGroup, on_delete=models.CASCADE)
    # Store the selected day/time block.
    timeslot = models.ForeignKey(Timeslot, on_delete=models.CASCADE)
    # Record whether the entry was scheduled automatically, edited, or left unscheduled.
    generation_status = models.CharField(
        max_length=20,
        choices=[
            ('Scheduled', 'Scheduled'),
            ('Unscheduled', 'Unscheduled'),
            ('Edited', 'Edited'),
        ],
        default='Scheduled',
    )
    # Mark whether the entry came from the automatic generator or manual user input.
    entry_source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='Automatic')
    # Optional note explaining why a manual edit or test entry was created.
    notes = models.TextField(blank=True, null=True)
    # Timestamp when the record was created.
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timeslot__day', 'timeslot__start_time']

    def __str__(self):
        return f"{self.course.course_code} - {self.timeslot}"


class Conflict(models.Model):
    # Tie the detected issue to a specific run so conflict history is preserved.
    generation_run = models.ForeignKey(
        GenerationRun,
        on_delete=models.CASCADE,
        related_name='conflicts',
        null=True,
        blank=True,
    )
    # Optionally link the conflict to the main timetable entry that triggered it.
    timetable_entry = models.ForeignKey(
        TimetableEntry,
        on_delete=models.CASCADE,
        related_name='conflicts',
        null=True,
        blank=True,
    )
    # Store the conflict category such as room clash or capacity conflict.
    conflict_type = models.CharField(max_length=100)
    # Explain the issue in plain language for administrators.
    description = models.TextField()
    # Suggest a practical remedial action.
    recommended_action = models.TextField(blank=True, null=True)
    # Show the seriousness of the issue.
    severity = models.CharField(
        max_length=20,
        choices=[('High', 'High'), ('Medium', 'Medium'), ('Low', 'Low')],
        default='High',
    )
    # Allow a conflict to be tracked as open or resolved.
    status = models.CharField(
        max_length=20,
        choices=[('Open', 'Open'), ('Resolved', 'Resolved')],
        default='Open',
    )
    # Timestamp when the system detected the issue.
    detected_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-detected_at']

    def __str__(self):
        return f"{self.conflict_type} - {self.severity}"


class AuditLog(models.Model):
    ACTION_CHOICES = [
        ('Create', 'Create'),
        ('Update', 'Update'),
        ('Delete', 'Delete'),
        ('Login', 'Login'),
        ('Logout', 'Logout'),
        ('Generate', 'Generate Timetable'),
        ('Detect', 'Detect Conflicts'),
        ('Export', 'Export'),
        ('Activate Run', 'Activate Run'),
        ('Manual Schedule', 'Manual Schedule'),
    ]

    # Capture the user who performed the action, if known.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    # Store the kind of action performed.
    action = models.CharField(max_length=30, choices=ACTION_CHOICES)
    # Record the model or functional area that was affected.
    model_name = models.CharField(max_length=100, blank=True)
    # Store the target object's identifier as text to support any model.
    object_id = models.CharField(max_length=50, blank=True)
    # Store a readable version of the affected object.
    object_repr = models.CharField(max_length=255, blank=True)
    # Hold a fuller business description of what happened.
    description = models.TextField(blank=True)
    # Capture the origin IP address when available.
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    # Timestamp the audit record.
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        actor_name = self.actor.username if self.actor else 'System'
        return f"{self.action} by {actor_name} on {self.created_at:%Y-%m-%d %H:%M}"
