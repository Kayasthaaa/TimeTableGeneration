Blocked/Invalid Run Update

What changed
- Automatic timetable generation now creates a candidate run first.
- The system validates that run immediately after generation.
- If any hard conflict is detected, the run is saved as Blocked/Invalid and is NOT activated.
- The previously active valid run remains active.
- Only runs with status Valid can be activated from Generation History.
- Blocked runs can still be reviewed through View Entries and View Conflicts.

Hard conflicts used to block activation
- Lecturer Clash
- Room Clash
- Student Group Clash
- Capacity Conflict
- Availability Conflict
- Incomplete Scheduling

Files changed
- scheduler/models.py
- scheduler/views.py
- scheduler/tests.py
- scheduler/admin.py
- templates/scheduler/generation_history.html
- templates/scheduler/conflict_list.html
- templates/scheduler/timetable_list.html
- scheduler/migrations/0004_generationrun_run_status.py

What to run after copying the files
python manage.py migrate
python manage.py runserver
