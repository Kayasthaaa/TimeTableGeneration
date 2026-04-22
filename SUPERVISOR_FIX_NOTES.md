# Supervisor Fix Notes – Rule-Based Timetable System

## What was fixed

### 1. Clearer code explanation
The core Python files were rewritten with inline comments and short function-level explanations so each important block now states its purpose directly in the code.

Main files updated with explanatory comments:
- `scheduler/models.py`
- `scheduler/forms.py`
- `scheduler/views.py`
- `scheduler/middleware.py`
- `scheduler/signals.py`
- `scheduler/admin.py`

### 2. Timetable generation looked broken
The previous generator treated a lecturer as unavailable unless an explicit `LecturerAvailability` record already existed for the exact timeslot.

That behaviour made the system appear broken when availability data was incomplete.

It now works like this:
- If no availability record exists, the lecturer is treated as available by default.
- If an availability record exists and is marked unavailable, the slot is blocked.

This fix is in `scheduler/views.py` inside `is_lecturer_available()`.

### 3. User could not choose time manually
The old design focused almost entirely on automatic generation. A supervisor could not properly create a manual timetable entry by choosing a course, room and timeslot directly.

A new manual scheduling workflow was added:
- `Create Manual Timetable Entry`
- choose **course**
- choose **room**
- choose **timeslot**
- optionally add notes
- optionally allow conflict for testing

Related routes:
- `/timetable/add/`
- `/timetable/edit/<id>/`
- `/timetable/delete/<id>/`

### 4. Supervisor could not create a conflict
Because the generator tries to avoid conflicts, the old UI gave no good way to intentionally create one for testing.

Now the manual timetable entry page includes a checkbox:
- **Allow conflict for testing**

When this is ticked, the system saves the entry even if it clashes, then refreshes the conflict report.

This makes it easy to demonstrate:
- lecturer clash
- room clash
- student group clash
- capacity conflict
- availability conflict

### 5. User management was missing
The system now includes application-level user management pages, not just Django admin.

New pages:
- `/users/`
- `/users/add/`
- `/users/edit/<id>/`
- `/users/delete/<id>/`

Staff users can now:
- create users
- edit users
- activate/deactivate users
- assign staff/superuser roles
- delete users (except their own active account)

### 6. Audit trail was missing
A new audit log system was added.

What it records:
- create/update/delete events for key records
- login and logout
- timetable generation
- conflict detection
- exports
- active run changes
- manual scheduling actions

Implementation files:
- `scheduler/models.py` → `AuditLog`
- `scheduler/middleware.py` → stores current user and IP per request
- `scheduler/signals.py` → writes audit entries automatically
- `/audit-logs/` → staff UI page for viewing the log

## How to demonstrate the fixed system

### A. Automatic generation demo
1. Create lecturers, rooms, groups, courses, and timeslots.
2. Click **Generate Timetable Automatically** on the dashboard.
3. Open **Timetable Entries**.
4. Show that a new run was created and entries were generated.

### B. Manual time selection demo
1. Open **Timetable Entries**.
2. Click **Create Manual Entry**.
3. Choose the exact course, room and timeslot.
4. Save.
5. Show that the new timetable entry appears immediately.

### C. Conflict creation demo
1. Open **Create Manual Entry**.
2. Choose a course and a timeslot that is already used.
3. Tick **Allow conflict for testing**.
4. Save.
5. Open **Conflict Report**.
6. Show the detected clash and the recommended action.

### D. User management demo
1. Open **User Management**.
2. Create a new user.
3. Edit role/status.
4. Show that the user appears in the list.

### E. Audit log demo
1. Create or edit any record.
2. Generate timetable or detect conflicts.
3. Open **Audit Log**.
4. Show the captured action, user, model, description and IP address.

## Technical note
A new migration was added:
- `scheduler/migrations/0003_timetableentry_entry_source_timetableentry_notes_and_more.py`

Run these commands after pulling the updated project:
```bash
python manage.py migrate
python manage.py runserver
```

## Validation performed
- `python manage.py check` → passed
- `python manage.py test scheduler -v 2` → passed
