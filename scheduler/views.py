import csv
from collections import Counter

from django.contrib import messages
from django.db.models import Q
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import AuthenticationForm
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import (
    CourseForm,
    LecturerAvailabilityForm,
    LecturerForm,
    ManualTimetableEntryForm,
    RoomForm,
    RuleForm,
    StudentGroupForm,
    TimeslotForm,
    UserManagementCreateForm,
    UserManagementUpdateForm,
)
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


User = get_user_model()

HARD_CONFLICT_TYPES = {
    'Lecturer Clash',
    'Room Clash',
    'Student Group Clash',
    'Capacity Conflict',
    'Availability Conflict',
    'Incomplete Scheduling',
}


# Restrict administration features such as user management and audit viewing to staff users.
staff_required = user_passes_test(lambda user: user.is_authenticated and user.is_staff, login_url='login')


def login_view(request):
    """Render the login form and authenticate a user into the system."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    form = AuthenticationForm(request, data=request.POST or None)

    if request.method == 'POST' and form.is_valid():
        login(request, form.get_user())
        messages.success(request, 'Login successful.')
        return redirect(request.POST.get('next') or 'dashboard')

    return render(request, 'registration/login.html', {'form': form})


def logout_view(request):
    """Sign the current user out of the application."""
    logout(request)
    messages.success(request, 'You have been logged out successfully.')
    return redirect('login')


def get_conflict_recommendation(conflict_type):
    """Return a plain-language recommendation for each conflict type."""
    conflict_type = (conflict_type or '').strip().lower()

    if conflict_type == 'lecturer clash':
        return 'Reassign one of the overlapping sessions to another available timeslot or allocate a different lecturer.'
    if conflict_type == 'room clash':
        return 'Move one of the conflicting classes to another available room with suitable capacity and room type.'
    if conflict_type == 'student group clash':
        return 'Reschedule one of the overlapping sessions to a free timeslot for the affected student group.'
    if conflict_type == 'capacity conflict':
        return 'Allocate a larger room or divide the affected group into smaller teaching sessions.'
    if conflict_type == 'availability conflict':
        return 'Move the session to a timeslot where the lecturer is marked available or assign another lecturer.'
    if conflict_type == 'incomplete scheduling':
        return 'Review available rooms, lecturer availability, and free timeslots, then regenerate or manually schedule the session.'
    return 'Review the conflicting timetable entry and apply an appropriate manual adjustment.'


def log_custom_action(request, action, description, model_name='', object_id='', object_repr=''):
    """Write non-CRUD business actions such as generation or export into the audit log."""
    AuditLog.objects.create(
        actor=request.user if request.user.is_authenticated else None,
        action=action,
        model_name=model_name,
        object_id=str(object_id) if object_id else '',
        object_repr=str(object_repr)[:255] if object_repr else '',
        description=description,
        ip_address=request.META.get('REMOTE_ADDR'),
    )


def get_active_run():
    """Return the single valid run currently marked as active."""
    return GenerationRun.objects.filter(is_active=True).order_by('-created_at').first()


def get_requested_run(request):
    """Return a run selected from the URL query string, otherwise fall back to the active run."""
    run_id = request.GET.get('run')
    if run_id:
        return GenerationRun.objects.filter(pk=run_id).first()
    return get_active_run()


def get_hard_conflict_count(run):
    """Count only hard conflicts that should block publication of a generated timetable."""
    if not run:
        return 0
    return Conflict.objects.filter(generation_run=run, conflict_type__in=HARD_CONFLICT_TYPES).count()


def finalize_generated_run(run):
    """Mark an automatic run as valid or blocked after conflict detection has completed."""
    if not run:
        return False, 0

    hard_conflict_count = get_hard_conflict_count(run)

    if hard_conflict_count == 0:
        GenerationRun.objects.update(is_active=False)
        run.run_status = 'Valid'
        run.is_active = True
        valid_note = 'Validated successfully. No hard conflicts were detected, so the run was activated.'
        run.notes = f"{(run.notes or '').strip()} {valid_note}".strip()
        run.save(update_fields=['run_status', 'is_active', 'notes'])
        return True, 0

    run.run_status = 'Blocked'
    run.is_active = False
    blocked_note = (
        f'Blocked after validation because {hard_conflict_count} hard conflict(s) were detected. '
        'The run was saved for review but was not activated.'
    )
    run.notes = f"{(run.notes or '').strip()} {blocked_note}".strip()
    run.save(update_fields=['run_status', 'is_active', 'notes'])
    return False, hard_conflict_count


def update_run_totals(run):
    """Refresh the summary counters stored on a generation run."""
    if not run:
        return

    run.total_entries = TimetableEntry.objects.filter(generation_run=run).count()
    run.unscheduled_sessions = Conflict.objects.filter(
        generation_run=run,
        conflict_type='Incomplete Scheduling',
    ).count()
    run.total_conflicts = Conflict.objects.filter(generation_run=run).count()
    run.save(update_fields=['total_entries', 'unscheduled_sessions', 'total_conflicts'])


def ensure_active_run_for_manual_entry():
    """Create an active run automatically if a user starts manual scheduling before generating."""
    active_run = get_active_run()
    if active_run:
        return active_run

    GenerationRun.objects.update(is_active=False)
    run_number = GenerationRun.objects.count() + 1
    return GenerationRun.objects.create(
        run_name=f'Manual Scheduling Run {run_number}',
        notes='Created automatically when a user added a manual timetable entry.',
        run_status='Valid',
        is_active=True,
    )


def render_form_page(request, form, title, cancel_url_name, helper_text=''):
    """Use one shared template for most create and update forms."""
    return render(
        request,
        'scheduler/form.html',
        {
            'form': form,
            'page_title': title,
            'cancel_url_name': cancel_url_name,
            'helper_text': helper_text,
        },
    )


def render_delete_page(request, obj, title, cancel_url_name):
    """Use one shared confirmation template for delete operations."""
    return render(
        request,
        'scheduler/confirm_delete.html',
        {
            'object': obj,
            'page_title': title,
            'cancel_url_name': cancel_url_name,
        },
    )


def is_lecturer_available(lecturer, timeslot):
    """
    Treat lecturers as available by default.

    This fixes the earlier behaviour where timetable generation appeared broken
    whenever explicit availability rows had not yet been entered for every slot.
    """
    availability_record = LecturerAvailability.objects.filter(
        lecturer=lecturer,
        timeslot=timeslot,
    ).first()

    if availability_record is None:
        return True

    return availability_record.availability_status


def has_lecturer_clash(lecturer, timeslot, run, exclude_entry_id=None):
    """Check whether the lecturer is already teaching in the selected slot."""
    queryset = TimetableEntry.objects.filter(
        generation_run=run,
        lecturer=lecturer,
        timeslot=timeslot,
    )
    if exclude_entry_id:
        queryset = queryset.exclude(id=exclude_entry_id)
    return queryset.exists()


def has_room_clash(room, timeslot, run, exclude_entry_id=None):
    """Check whether the room is already booked in the selected slot."""
    queryset = TimetableEntry.objects.filter(
        generation_run=run,
        room=room,
        timeslot=timeslot,
    )
    if exclude_entry_id:
        queryset = queryset.exclude(id=exclude_entry_id)
    return queryset.exists()


def has_group_clash(student_group, timeslot, run, exclude_entry_id=None):
    """Check whether the student group already has another class in the selected slot."""
    queryset = TimetableEntry.objects.filter(
        generation_run=run,
        student_group=student_group,
        timeslot=timeslot,
    )
    if exclude_entry_id:
        queryset = queryset.exclude(id=exclude_entry_id)
    return queryset.exists()


def room_capacity_ok(room, student_group):
    """Return True only when the room can hold the whole student group."""
    return room.capacity >= student_group.size


def soft_penalty(course, room, timeslot):
    """Calculate a simple penalty score used to prefer better timetable placements."""
    penalty = 0

    # Penalise room-type mismatch so preferred learning spaces are selected first.
    if room.room_type != course.preferred_room_type:
        penalty += 2

    # Lightly spread sessions away from the latest slot of the day when possible.
    if timeslot.start_time.hour >= 16:
        penalty += 1

    return penalty


def validate_timetable_entry(course, room, timeslot, run, exclude_entry_id=None):
    """Return human-readable validation problems for a manual timetable entry."""
    issues = []

    if not is_lecturer_available(course.lecturer, timeslot):
        issues.append(('timeslot', 'The selected lecturer is marked unavailable for this timeslot.'))
    if has_lecturer_clash(course.lecturer, timeslot, run, exclude_entry_id=exclude_entry_id):
        issues.append(('timeslot', 'This lecturer already has another timetable entry in the selected timeslot.'))
    if has_group_clash(course.student_group, timeslot, run, exclude_entry_id=exclude_entry_id):
        issues.append(('timeslot', 'This student group already has another timetable entry in the selected timeslot.'))
    if has_room_clash(room, timeslot, run, exclude_entry_id=exclude_entry_id):
        issues.append(('room', 'The selected room is already allocated to another timetable entry in this timeslot.'))
    if not room_capacity_ok(room, course.student_group):
        issues.append(('room', 'The selected room capacity is too small for the student group attached to this course.'))

    return issues


def detect_conflicts_for_run(run):
    """Rebuild the conflict report for one timetable run using the current entries."""
    if not run:
        return 0

    # Keep incomplete-scheduling records because they reflect generator failure, not duplicate entry checks.
    Conflict.objects.filter(generation_run=run).exclude(conflict_type='Incomplete Scheduling').delete()

    entries = list(
        TimetableEntry.objects.select_related(
            'course',
            'lecturer',
            'room',
            'student_group',
            'timeslot',
        ).filter(generation_run=run)
    )

    created_keys = set()

    for entry in entries:
        # Check explicit availability conflicts.
        if not is_lecturer_available(entry.lecturer, entry.timeslot):
            key = ('Availability Conflict', entry.id)
            if key not in created_keys:
                Conflict.objects.create(
                    generation_run=run,
                    timetable_entry=entry,
                    conflict_type='Availability Conflict',
                    description=f'{entry.lecturer.lecturer_name} is unavailable for {entry.timeslot}.',
                    recommended_action=get_conflict_recommendation('Availability Conflict'),
                    severity='High',
                    status='Open',
                )
                created_keys.add(key)

        # Check room capacity conflicts.
        if entry.room.capacity < entry.student_group.size:
            key = ('Capacity Conflict', entry.id)
            if key not in created_keys:
                Conflict.objects.create(
                    generation_run=run,
                    timetable_entry=entry,
                    conflict_type='Capacity Conflict',
                    description=(
                        f'{entry.room.room_name} has capacity {entry.room.capacity}, '
                        f'which is insufficient for {entry.student_group.group_name} ({entry.student_group.size} students).'
                    ),
                    recommended_action=get_conflict_recommendation('Capacity Conflict'),
                    severity='Medium',
                    status='Open',
                )
                created_keys.add(key)

    # Compare entries pairwise so each clash is reported once instead of duplicated repeatedly.
    for index, entry in enumerate(entries):
        for other in entries[index + 1:]:
            if entry.timeslot_id != other.timeslot_id:
                continue

            if entry.lecturer_id == other.lecturer_id:
                key = ('Lecturer Clash', tuple(sorted([entry.id, other.id])))
                if key not in created_keys:
                    Conflict.objects.create(
                        generation_run=run,
                        timetable_entry=entry,
                        conflict_type='Lecturer Clash',
                        description=(
                            f'{entry.lecturer.lecturer_name} is assigned to both '
                            f'{entry.course.course_code} and {other.course.course_code} in {entry.timeslot}.'
                        ),
                        recommended_action=get_conflict_recommendation('Lecturer Clash'),
                        severity='High',
                        status='Open',
                    )
                    created_keys.add(key)

            if entry.room_id == other.room_id:
                key = ('Room Clash', tuple(sorted([entry.id, other.id])))
                if key not in created_keys:
                    Conflict.objects.create(
                        generation_run=run,
                        timetable_entry=entry,
                        conflict_type='Room Clash',
                        description=(
                            f'{entry.room.room_name} is allocated to both '
                            f'{entry.course.course_code} and {other.course.course_code} in {entry.timeslot}.'
                        ),
                        recommended_action=get_conflict_recommendation('Room Clash'),
                        severity='High',
                        status='Open',
                    )
                    created_keys.add(key)

            if entry.student_group_id == other.student_group_id:
                key = ('Student Group Clash', tuple(sorted([entry.id, other.id])))
                if key not in created_keys:
                    Conflict.objects.create(
                        generation_run=run,
                        timetable_entry=entry,
                        conflict_type='Student Group Clash',
                        description=(
                            f'{entry.student_group.group_name} is assigned to both '
                            f'{entry.course.course_code} and {other.course.course_code} in {entry.timeslot}.'
                        ),
                        recommended_action=get_conflict_recommendation('Student Group Clash'),
                        severity='High',
                        status='Open',
                    )
                    created_keys.add(key)

    update_run_totals(run)
    return Conflict.objects.filter(generation_run=run).count()


@login_required
def dashboard(request):
    """Show the dashboard summary and chart data for the active timetable run."""
    active_run = get_active_run()

    if active_run:
        entries = TimetableEntry.objects.select_related(
            'course',
            'lecturer',
            'room',
            'student_group',
            'timeslot',
        ).filter(generation_run=active_run)

        conflict_count = Conflict.objects.filter(generation_run=active_run).count()
        scheduled_count = entries.filter(generation_status='Scheduled').count()
        edited_count = entries.filter(generation_status='Edited').count()
        unscheduled_conflict_count = Conflict.objects.filter(
            generation_run=active_run,
            conflict_type='Incomplete Scheduling',
        ).count()
    else:
        entries = TimetableEntry.objects.none()
        conflict_count = 0
        scheduled_count = 0
        edited_count = 0
        unscheduled_conflict_count = 0

    day_counter = Counter()
    room_counter = Counter()
    lecturer_counter = Counter()

    for entry in entries:
        day_counter[entry.timeslot.day] += 1
        room_counter[entry.room.room_name] += 1
        lecturer_counter[entry.lecturer.lecturer_name] += 1

    ordered_days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']

    context = {
        'lecturer_count': Lecturer.objects.count(),
        'room_count': Room.objects.count(),
        'group_count': StudentGroup.objects.count(),
        'course_count': Course.objects.count(),
        'timeslot_count': Timeslot.objects.count(),
        'user_count': User.objects.count(),
        'entry_count': entries.count(),
        'conflict_count': conflict_count,
        'hard_rule_count': Rule.objects.filter(rule_type='Hard').count(),
        'soft_rule_count': Rule.objects.filter(rule_type='Soft').count(),
        'scheduled_count': scheduled_count,
        'edited_count': edited_count,
        'unscheduled_conflict_count': unscheduled_conflict_count,
        'day_labels': ordered_days,
        'day_values': [day_counter.get(day, 0) for day in ordered_days],
        'room_labels': list(room_counter.keys()),
        'room_values': list(room_counter.values()),
        'lecturer_labels': list(lecturer_counter.keys()),
        'lecturer_values': list(lecturer_counter.values()),
        'active_run': active_run,
        'run_history': GenerationRun.objects.all()[:10],
    }
    return render(request, 'scheduler/dashboard.html', context)


@login_required
def lecturer_list(request):
    lecturers = Lecturer.objects.all()
    return render(request, 'scheduler/lecturer_list.html', {'lecturers': lecturers})


@login_required
def lecturer_create(request):
    if request.method == 'POST':
        form = LecturerForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Lecturer added successfully.')
            return redirect('lecturer_list')
    else:
        form = LecturerForm()
    return render_form_page(request, form, 'Add Lecturer', 'lecturer_list')


@login_required
def lecturer_update(request, pk):
    lecturer = get_object_or_404(Lecturer, pk=pk)
    if request.method == 'POST':
        form = LecturerForm(request.POST, instance=lecturer)
        if form.is_valid():
            form.save()
            messages.success(request, 'Lecturer updated successfully.')
            return redirect('lecturer_list')
    else:
        form = LecturerForm(instance=lecturer)
    return render_form_page(request, form, 'Edit Lecturer', 'lecturer_list')


@login_required
def lecturer_delete(request, pk):
    lecturer = get_object_or_404(Lecturer, pk=pk)
    if request.method == 'POST':
        lecturer.delete()
        messages.success(request, 'Lecturer deleted successfully.')
        return redirect('lecturer_list')
    return render_delete_page(request, lecturer, 'Delete Lecturer', 'lecturer_list')


@login_required
def room_list(request):
    rooms = Room.objects.all()
    return render(request, 'scheduler/room_list.html', {'rooms': rooms})


@login_required
def room_create(request):
    if request.method == 'POST':
        form = RoomForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Room added successfully.')
            return redirect('room_list')
    else:
        form = RoomForm()
    return render_form_page(request, form, 'Add Room', 'room_list')


@login_required
def room_update(request, pk):
    room = get_object_or_404(Room, pk=pk)
    if request.method == 'POST':
        form = RoomForm(request.POST, instance=room)
        if form.is_valid():
            form.save()
            messages.success(request, 'Room updated successfully.')
            return redirect('room_list')
    else:
        form = RoomForm(instance=room)
    return render_form_page(request, form, 'Edit Room', 'room_list')


@login_required
def room_delete(request, pk):
    room = get_object_or_404(Room, pk=pk)
    if request.method == 'POST':
        room.delete()
        messages.success(request, 'Room deleted successfully.')
        return redirect('room_list')
    return render_delete_page(request, room, 'Delete Room', 'room_list')


@login_required
def group_list(request):
    groups = StudentGroup.objects.all()
    return render(request, 'scheduler/group_list.html', {'groups': groups})


@login_required
def group_create(request):
    if request.method == 'POST':
        form = StudentGroupForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Student group added successfully.')
            return redirect('group_list')
    else:
        form = StudentGroupForm()
    return render_form_page(request, form, 'Add Student Group', 'group_list')


@login_required
def group_update(request, pk):
    group = get_object_or_404(StudentGroup, pk=pk)
    if request.method == 'POST':
        form = StudentGroupForm(request.POST, instance=group)
        if form.is_valid():
            form.save()
            messages.success(request, 'Student group updated successfully.')
            return redirect('group_list')
    else:
        form = StudentGroupForm(instance=group)
    return render_form_page(request, form, 'Edit Student Group', 'group_list')


@login_required
def group_delete(request, pk):
    group = get_object_or_404(StudentGroup, pk=pk)
    if request.method == 'POST':
        group.delete()
        messages.success(request, 'Student group deleted successfully.')
        return redirect('group_list')
    return render_delete_page(request, group, 'Delete Student Group', 'group_list')


@login_required
def course_list(request):
    courses = Course.objects.select_related('lecturer', 'student_group').all()
    return render(request, 'scheduler/course_list.html', {'courses': courses})


@login_required
def course_create(request):
    if request.method == 'POST':
        form = CourseForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Course added successfully.')
            return redirect('course_list')
    else:
        form = CourseForm()
    return render_form_page(request, form, 'Add Course', 'course_list')


@login_required
def course_update(request, pk):
    course = get_object_or_404(Course, pk=pk)
    if request.method == 'POST':
        form = CourseForm(request.POST, instance=course)
        if form.is_valid():
            form.save()
            messages.success(request, 'Course updated successfully.')
            return redirect('course_list')
    else:
        form = CourseForm(instance=course)
    return render_form_page(request, form, 'Edit Course', 'course_list')


@login_required
def course_delete(request, pk):
    course = get_object_or_404(Course, pk=pk)
    if request.method == 'POST':
        course.delete()
        messages.success(request, 'Course deleted successfully.')
        return redirect('course_list')
    return render_delete_page(request, course, 'Delete Course', 'course_list')


@login_required
def timeslot_list(request):
    timeslots = Timeslot.objects.all()
    return render(request, 'scheduler/timeslot_list.html', {'timeslots': timeslots})


@login_required
def timeslot_create(request):
    if request.method == 'POST':
        form = TimeslotForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Timeslot added successfully.')
            return redirect('timeslot_list')
    else:
        form = TimeslotForm()
    return render_form_page(
        request,
        form,
        'Add Timeslot',
        'timeslot_list',
        helper_text='Create timetable windows manually so the supervisor can see the exact day and start/end time selected by the user.',
    )


@login_required
def timeslot_update(request, pk):
    timeslot = get_object_or_404(Timeslot, pk=pk)
    if request.method == 'POST':
        form = TimeslotForm(request.POST, instance=timeslot)
        if form.is_valid():
            form.save()
            messages.success(request, 'Timeslot updated successfully.')
            return redirect('timeslot_list')
    else:
        form = TimeslotForm(instance=timeslot)
    return render_form_page(request, form, 'Edit Timeslot', 'timeslot_list')


@login_required
def timeslot_delete(request, pk):
    timeslot = get_object_or_404(Timeslot, pk=pk)
    if request.method == 'POST':
        timeslot.delete()
        messages.success(request, 'Timeslot deleted successfully.')
        return redirect('timeslot_list')
    return render_delete_page(request, timeslot, 'Delete Timeslot', 'timeslot_list')


@login_required
def availability_list(request):
    availabilities = LecturerAvailability.objects.select_related('lecturer', 'timeslot').all()
    return render(request, 'scheduler/availability_list.html', {'availabilities': availabilities})


@login_required
def availability_create(request):
    if request.method == 'POST':
        form = LecturerAvailabilityForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Availability record added successfully.')
            return redirect('availability_list')
    else:
        form = LecturerAvailabilityForm()
    return render_form_page(request, form, 'Add Lecturer Availability', 'availability_list')


@login_required
def availability_update(request, pk):
    availability = get_object_or_404(LecturerAvailability, pk=pk)
    if request.method == 'POST':
        form = LecturerAvailabilityForm(request.POST, instance=availability)
        if form.is_valid():
            form.save()
            messages.success(request, 'Availability record updated successfully.')
            return redirect('availability_list')
    else:
        form = LecturerAvailabilityForm(instance=availability)
    return render_form_page(request, form, 'Edit Lecturer Availability', 'availability_list')


@login_required
def availability_delete(request, pk):
    availability = get_object_or_404(LecturerAvailability, pk=pk)
    if request.method == 'POST':
        availability.delete()
        messages.success(request, 'Availability record deleted successfully.')
        return redirect('availability_list')
    return render_delete_page(request, availability, 'Delete Lecturer Availability', 'availability_list')


@login_required
def rule_list(request):
    rules = Rule.objects.all()
    return render(request, 'scheduler/rule_list.html', {'rules': rules})


@login_required
def rule_create(request):
    if request.method == 'POST':
        form = RuleForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Rule added successfully.')
            return redirect('rule_list')
    else:
        form = RuleForm()
    return render_form_page(request, form, 'Add Rule', 'rule_list')


@login_required
def rule_update(request, pk):
    rule = get_object_or_404(Rule, pk=pk)
    if request.method == 'POST':
        form = RuleForm(request.POST, instance=rule)
        if form.is_valid():
            form.save()
            messages.success(request, 'Rule updated successfully.')
            return redirect('rule_list')
    else:
        form = RuleForm(instance=rule)
    return render_form_page(request, form, 'Edit Rule', 'rule_list')


@login_required
def rule_delete(request, pk):
    rule = get_object_or_404(Rule, pk=pk)
    if request.method == 'POST':
        rule.delete()
        messages.success(request, 'Rule deleted successfully.')
        return redirect('rule_list')
    return render_delete_page(request, rule, 'Delete Rule', 'rule_list')


@login_required
def generate_timetable(request):
    """Generate a new timetable run from the current courses, rooms, and timeslots."""
    courses = list(Course.objects.select_related('lecturer', 'student_group').all())
    rooms = list(Room.objects.filter(status='Available'))
    timeslots = list(Timeslot.objects.filter(status='Active'))

    if not courses:
        messages.warning(request, 'No courses found. Please create course records before generating a timetable.')
        return redirect('dashboard')
    if not rooms:
        messages.warning(request, 'No available rooms found. Please create or activate rooms before generating a timetable.')
        return redirect('dashboard')
    if not timeslots:
        messages.warning(request, 'No active timeslots found. Please create timeslots before generating a timetable.')
        return redirect('dashboard')

    previous_active_run = get_active_run()
    run_count = GenerationRun.objects.count() + 1
    current_run = GenerationRun.objects.create(
        run_name=f'Generation Run {run_count}',
        notes='Automatically generated timetable batch. Validation is pending until conflict detection finishes.',
        run_status='Draft',
        is_active=False,
    )

    weekday_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']
    timeslots = sorted(timeslots, key=lambda slot: (weekday_order.index(slot.day), slot.start_time))

    # Prioritise larger and more constrained courses first.
    courses.sort(key=lambda course: (-course.student_group.size, -course.sessions_per_week, course.lecturer.lecturer_name))

    unscheduled_count = 0
    created_entries = 0

    for course in courses:
        for _ in range(course.sessions_per_week):
            best_option = None
            best_penalty = None

            for timeslot in timeslots:
                if not is_lecturer_available(course.lecturer, timeslot):
                    continue
                if has_lecturer_clash(course.lecturer, timeslot, current_run):
                    continue
                if has_group_clash(course.student_group, timeslot, current_run):
                    continue

                for room in rooms:
                    if has_room_clash(room, timeslot, current_run):
                        continue
                    if not room_capacity_ok(room, course.student_group):
                        continue

                    penalty = soft_penalty(course, room, timeslot)

                    if best_option is None or penalty < best_penalty:
                        best_option = (room, timeslot)
                        best_penalty = penalty

            if best_option:
                room, timeslot = best_option
                TimetableEntry.objects.create(
                    generation_run=current_run,
                    course=course,
                    lecturer=course.lecturer,
                    room=room,
                    student_group=course.student_group,
                    timeslot=timeslot,
                    generation_status='Scheduled',
                    entry_source='Automatic',
                    notes='Placed by the automatic timetable generator.',
                )
                created_entries += 1
            else:
                unscheduled_count += 1
                Conflict.objects.create(
                    generation_run=current_run,
                    timetable_entry=None,
                    conflict_type='Incomplete Scheduling',
                    description=f'Unable to schedule session for {course.course_code} - {course.course_title}.',
                    recommended_action=get_conflict_recommendation('Incomplete Scheduling'),
                    severity='High',
                    status='Open',
                )

    current_run.total_entries = created_entries
    current_run.unscheduled_sessions = unscheduled_count
    current_run.save(update_fields=['total_entries', 'unscheduled_sessions'])

    detect_conflicts_for_run(current_run)
    is_valid_run, hard_conflict_count = finalize_generated_run(current_run)

    if is_valid_run:
        log_custom_action(
            request,
            action='Generate',
            model_name='GenerationRun',
            object_id=current_run.pk,
            object_repr=current_run.run_name,
            description=(
                f'Timetable generation completed for {current_run.run_name}. '
                f'Scheduled entries: {created_entries}. Unscheduled sessions: {unscheduled_count}. '
                'Validation passed and the run was activated.'
            ),
        )
        messages.success(
            request,
            f'Timetable generation completed successfully. Scheduled entries: {created_entries}. '
            f'Unscheduled sessions: {unscheduled_count}. The run passed validation and is now active.',
        )
        return redirect('timetable_list')

    previous_run_text = (
        f' The previously active run ({previous_active_run.run_name}) remains active.'
        if previous_active_run else
        ' There is currently no active published timetable run.'
    )
    log_custom_action(
        request,
        action='Generate',
        model_name='GenerationRun',
        object_id=current_run.pk,
        object_repr=current_run.run_name,
        description=(
            f'Timetable generation completed for {current_run.run_name}, but the run was blocked. '
            f'Scheduled entries: {created_entries}. Unscheduled sessions: {unscheduled_count}. '
            f'Hard conflicts found: {hard_conflict_count}. The run was saved for review and was not activated.'
        ),
    )
    messages.error(
        request,
        f'Timetable generation finished, but the run was blocked because {hard_conflict_count} hard conflict(s) were detected.'
        f'{previous_run_text}',
    )
    return redirect(f"{reverse('conflict_list')}?run={current_run.pk}")


@login_required
def timetable_list(request):
    """Display timetable entries for the requested run, falling back to the active run."""
    selected_run = get_requested_run(request)

    if selected_run:
        entries = TimetableEntry.objects.select_related(
            'course',
            'lecturer',
            'room',
            'student_group',
            'timeslot',
            'generation_run',
        ).filter(generation_run=selected_run)
    else:
        entries = TimetableEntry.objects.none()

    day_filter = request.GET.get('day', '')
    lecturer_filter = request.GET.get('lecturer', '')
    source_filter = request.GET.get('source', '')

    if day_filter:
        entries = entries.filter(timeslot__day=day_filter)
    if lecturer_filter:
        entries = entries.filter(lecturer__id=lecturer_filter)
    if source_filter:
        entries = entries.filter(entry_source=source_filter)

    context = {
        'entries': entries,
        'days': ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'],
        'lecturers': Lecturer.objects.all(),
        'selected_day': day_filter,
        'selected_lecturer': lecturer_filter,
        'selected_source': source_filter,
        'active_run': selected_run,
        'run_history': GenerationRun.objects.all(),
        'allow_entry_delete': bool(selected_run and not selected_run.is_active),
    }
    return render(request, 'scheduler/timetable_list.html', context)


@login_required
def timetable_entry_create(request):
    """Allow administrators to select an exact course, room, and timeslot manually."""
    active_run = ensure_active_run_for_manual_entry()

    if request.method == 'POST':
        form = ManualTimetableEntryForm(request.POST)
        if form.is_valid():
            entry = form.save(commit=False)
            entry.generation_run = active_run
            entry.lecturer = entry.course.lecturer
            entry.student_group = entry.course.student_group
            entry.generation_status = 'Edited'
            entry.entry_source = 'Manual'

            issues = validate_timetable_entry(entry.course, entry.room, entry.timeslot, active_run)
            allow_conflict = form.cleaned_data.get('allow_conflict_for_testing')

            if issues and not allow_conflict:
                for field_name, issue in issues:
                    form.add_error(field_name, issue)
            else:
                entry.save()
                detect_conflicts_for_run(active_run)
                update_run_totals(active_run)
                log_custom_action(
                    request,
                    action='Manual Schedule',
                    model_name='TimetableEntry',
                    object_id=entry.pk,
                    object_repr=str(entry),
                    description='A timetable entry was created manually from the user interface.',
                )

                if allow_conflict and issues:
                    messages.warning(
                        request,
                        'Manual timetable entry saved in testing mode. Because the testing override was enabled, the system allowed the conflict and refreshed the conflict report.',
                    )
                else:
                    messages.success(request, 'Manual timetable entry saved successfully.')
                return redirect('timetable_list')
    else:
        form = ManualTimetableEntryForm()

    return render_form_page(
        request,
        form,
        'Create Manual Timetable Entry',
        'timetable_list',
        helper_text=(
            'Use this page when the supervisor wants to select the exact timeslot manually instead of relying on automatic allocation. '
            'You can also tick the testing override to intentionally create a clash for conflict-detection demonstration.'
        ),
    )


@login_required
def timetable_entry_update(request, pk):
    """Allow manual correction of an existing timetable entry."""
    entry = get_object_or_404(TimetableEntry, pk=pk)
    run = entry.generation_run or ensure_active_run_for_manual_entry()

    if request.method == 'POST':
        form = ManualTimetableEntryForm(request.POST, instance=entry)
        if form.is_valid():
            updated_entry = form.save(commit=False)
            updated_entry.generation_run = run
            updated_entry.lecturer = updated_entry.course.lecturer
            updated_entry.student_group = updated_entry.course.student_group
            updated_entry.generation_status = 'Edited'
            updated_entry.entry_source = 'Manual'

            issues = validate_timetable_entry(
                updated_entry.course,
                updated_entry.room,
                updated_entry.timeslot,
                run,
                exclude_entry_id=updated_entry.id,
            )
            allow_conflict = form.cleaned_data.get('allow_conflict_for_testing')

            if issues and not allow_conflict:
                for field_name, issue in issues:
                    form.add_error(field_name, issue)
            else:
                updated_entry.save()
                detect_conflicts_for_run(run)
                update_run_totals(run)
                messages.success(request, 'Timetable entry updated successfully.')
                return redirect('timetable_list')
    else:
        form = ManualTimetableEntryForm(instance=entry)

    return render_form_page(request, form, 'Edit Timetable Entry', 'timetable_list')


@login_required
def timetable_entry_delete(request, pk):
    """Delete a timetable entry only from a non-active run and reset the run to draft review state."""
    entry = get_object_or_404(
        TimetableEntry.objects.select_related(
            'generation_run',
            'course',
            'lecturer',
            'room',
            'timeslot',
        ),
        pk=pk,
    )
    run = entry.generation_run

    if not run:
        messages.warning(request, 'This timetable entry is not linked to a generation run.')
        return redirect('timetable_list')

    if run.is_active:
        messages.warning(
            request,
            'Entries from the currently active timetable cannot be deleted directly. Activate another valid run first if you want to modify this one.',
        )
        return redirect(f"{reverse('timetable_list')}?run={run.id}")

    if request.method == 'POST':
        run_name = run.run_name
        run_id = run.id
        entry_id = entry.pk
        entry_label = f'{entry.course} | {entry.room} | {entry.timeslot}'

        entry.delete()

        # Any manual deletion invalidates the previous validation snapshot for this run.
        cleared_conflicts = run.conflicts.count()
        if cleared_conflicts:
            run.conflicts.all().delete()

        run.total_entries = run.timetable_entries.count()
        run.total_conflicts = 0
        run.run_status = 'Draft'
        run.notes = (
            'This run was manually edited after generation. Previous validation results were cleared and the run now requires review.'
        )
        run.save(update_fields=['total_entries', 'total_conflicts', 'run_status', 'notes'])

        log_custom_action(
            request,
            action='Delete',
            model_name='TimetableEntry',
            object_id=entry_id,
            object_repr=entry_label,
            description=(
                f'Timetable entry deleted from {run_name}. The run was marked as Draft and {cleared_conflicts} stored conflicts were cleared.'
            ),
        )

        messages.success(
            request,
            f'The timetable entry was deleted successfully. {run_name} is now marked as Draft and requires review.',
        )
        return redirect(f"{reverse('timetable_list')}?run={run_id}")

    return render(
        request,
        'scheduler/timetable_entry_confirm_delete.html',
        {
            'entry': entry,
            'selected_run': run,
        },
    )


@login_required
def detect_conflicts(request):
    """Re-run conflict detection for the requested run, falling back to the active timetable run."""
    selected_run = get_requested_run(request)

    if not selected_run:
        messages.warning(request, 'No timetable run found to validate.')
        return redirect('conflict_list')

    total_conflicts = detect_conflicts_for_run(selected_run)
    if selected_run.run_status in {'Draft', 'Blocked'}:
        finalize_generated_run(selected_run)
    log_custom_action(
        request,
        action='Detect',
        model_name='GenerationRun',
        object_id=selected_run.pk,
        object_repr=selected_run.run_name,
        description=f'Conflict detection was executed for {selected_run.run_name}. Total conflicts found: {total_conflicts}.',
    )

    messages.success(request, f'Conflict detection completed for {selected_run.run_name}.')
    return redirect(f"{reverse('conflict_list')}?run={selected_run.pk}")


@login_required
def conflict_list(request):
    """Display conflicts for the requested run, falling back to the active run."""
    selected_run = get_requested_run(request)
    conflicts = Conflict.objects.filter(generation_run=selected_run) if selected_run else Conflict.objects.none()

    return render(
        request,
        'scheduler/conflict_list.html',
        {
            'conflicts': conflicts,
            'active_run': selected_run,
            'run_history': GenerationRun.objects.all(),
        },
    )


@login_required
def generation_history(request):
    """Show previous generation runs so the user can review or activate valid runs."""
    runs = GenerationRun.objects.all()
    return render(request, 'scheduler/generation_history.html', {'runs': runs, 'active_run': get_active_run()})


@login_required
def set_active_run(request, pk):
    """Mark one valid generation run as the active run shown in the dashboard and reports."""
    selected_run = get_object_or_404(GenerationRun, pk=pk)

    if selected_run.run_status != 'Valid':
        messages.error(request, 'Blocked or draft runs cannot be activated. Resolve the hard conflicts first, then generate a new valid timetable.')
        return redirect('generation_history')

    GenerationRun.objects.update(is_active=False)
    selected_run.is_active = True
    selected_run.save(update_fields=['is_active'])
    log_custom_action(
        request,
        action='Activate Run',
        model_name='GenerationRun',
        object_id=selected_run.pk,
        object_repr=selected_run.run_name,
        description=f'{selected_run.run_name} was marked as the active timetable run.',
    )
    messages.success(request, f'{selected_run.run_name} is now the active run.')
    return redirect('dashboard')



@staff_required
def generation_run_delete(request, pk):
    """Allow staff users to delete a non-active generation run and its related records."""
    selected_run = get_object_or_404(GenerationRun, pk=pk)

    if selected_run.is_active:
        messages.warning(
            request,
            'The currently active timetable run cannot be deleted. Activate another valid run first, then delete this one if needed.',
        )
        return redirect('generation_history')

    if request.method == 'POST':
        run_name = selected_run.run_name
        entry_count = selected_run.timetable_entries.count()
        conflict_count = selected_run.conflicts.count()
        run_id = selected_run.pk

        selected_run.delete()

        log_custom_action(
            request,
            action='Delete',
            model_name='GenerationRun',
            object_id=run_id,
            object_repr=run_name,
            description=(
                f'{run_name} was deleted from generation history. {entry_count} timetable entries and {conflict_count} related conflicts were removed with the run.'
            ),
        )

        messages.success(request, f'{run_name} was deleted successfully.')
        return redirect('generation_history')

    return render_delete_page(
        request,
        selected_run,
        'Delete Generated Timetable Run',
        'generation_history',
    )


@login_required
def export_conflicts_csv(request):
    """Export the selected run's conflict report to CSV."""
    active_run = get_requested_run(request)
    conflicts = Conflict.objects.filter(generation_run=active_run) if active_run else Conflict.objects.none()

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="conflicts.csv"'

    writer = csv.writer(response)
    writer.writerow(['Conflict Type', 'Description', 'Severity', 'Status', 'Recommended Action', 'Date Detected'])

    for conflict in conflicts:
        writer.writerow([
            conflict.conflict_type,
            conflict.description,
            conflict.severity,
            conflict.status,
            conflict.recommended_action,
            conflict.detected_at,
        ])

    log_custom_action(
        request,
        action='Export',
        model_name='Conflict',
        object_repr='conflicts.csv',
        description='Conflict report exported as CSV.',
    )
    return response


@login_required
def export_timetable_csv(request):
    """Export the selected run's timetable entries to CSV."""
    active_run = get_requested_run(request)
    entries = (
        TimetableEntry.objects.select_related('course', 'lecturer', 'room', 'student_group', 'timeslot').filter(generation_run=active_run)
        if active_run
        else TimetableEntry.objects.none()
    )

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="timetable.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Course Code',
        'Course Title',
        'Lecturer',
        'Student Group',
        'Room',
        'Day',
        'Start Time',
        'End Time',
        'Status',
        'Source',
        'Created At',
    ])

    for entry in entries:
        writer.writerow([
            entry.course.course_code,
            entry.course.course_title,
            entry.lecturer.lecturer_name,
            entry.student_group.group_name,
            entry.room.room_name,
            entry.timeslot.day,
            entry.timeslot.start_time,
            entry.timeslot.end_time,
            entry.generation_status,
            entry.entry_source,
            entry.created_at,
        ])

    log_custom_action(
        request,
        action='Export',
        model_name='TimetableEntry',
        object_repr='timetable.csv',
        description='Timetable exported as CSV.',
    )
    return response


@staff_required
def user_list(request):
    """Allow staff users to view and manage application accounts."""
    users = User.objects.all().order_by('username')
    return render(request, 'scheduler/user_list.html', {'users': users})


@staff_required
def user_create(request):
    """Allow staff users to create new accounts from the UI."""
    if request.method == 'POST':
        form = UserManagementCreateForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'User account created successfully.')
            return redirect('user_list')
    else:
        form = UserManagementCreateForm()

    return render_form_page(
        request,
        form,
        'Create User Account',
        'user_list',
        helper_text='Create login accounts here so the supervisor can see that users are managed within the system and not only through Django admin.',
    )


@staff_required
def user_update(request, pk):
    """Allow staff users to update an existing account."""
    user_obj = get_object_or_404(User, pk=pk)

    if request.method == 'POST':
        form = UserManagementUpdateForm(request.POST, instance=user_obj)
        if form.is_valid():
            form.save()
            messages.success(request, 'User account updated successfully.')
            return redirect('user_list')
    else:
        form = UserManagementUpdateForm(instance=user_obj)

    return render_form_page(request, form, 'Edit User Account', 'user_list')


@staff_required
def user_delete(request, pk):
    """Allow staff users to delete another account when appropriate."""
    user_obj = get_object_or_404(User, pk=pk)

    if user_obj == request.user:
        messages.warning(request, 'You cannot delete the account you are currently logged in with.')
        return redirect('user_list')

    if request.method == 'POST':
        user_obj.delete()
        messages.success(request, 'User account deleted successfully.')
        return redirect('user_list')

    return render_delete_page(request, user_obj, 'Delete User Account', 'user_list')


@staff_required
def audit_log_list(request):
    """Display an audit trail of actions performed within the system."""
    action_filter = request.GET.get('action', '')
    search_text = request.GET.get('q', '')

    logs = AuditLog.objects.select_related('actor').all()

    if action_filter:
        logs = logs.filter(action=action_filter)
    if search_text:
        logs = logs.filter(Q(description__icontains=search_text) | Q(object_repr__icontains=search_text))

    context = {
        'logs': logs[:200],
        'selected_action': action_filter,
        'search_text': search_text,
        'action_choices': [choice[0] for choice in AuditLog.ACTION_CHOICES],
    }
    return render(request, 'scheduler/audit_log_list.html', context)
