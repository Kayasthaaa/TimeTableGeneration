Final integrated update

This packaged version combines the agreed improvements:
- clearer, commented timetable workflow already present in the codebase
- automatic generation validates each candidate run before publication
- blocked/invalid runs are saved for review and cannot be activated
- valid runs can be activated from generation history
- manual timetable entry supports exact timeslot selection
- admin/test override still allows intentional conflict creation for demonstrations
- user management and audit logging remain available
- generation history now supports deleting non-active runs
- timetable entries can only be deleted from non-active runs; deleting one marks that run as Draft and clears the old validation snapshot
- dashboard chart containers now use fixed responsive wrappers so the charts no longer stretch vertically
- requirements.txt has been normalised to plain UTF-8 text

Recommended startup steps on Windows PowerShell
1. Open the project folder.
2. Create a fresh virtual environment:
   python -m venv venv
3. Activate it:
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\venv\Scripts\Activate.ps1
4. Install dependencies:
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
5. Apply migrations and run:
   python manage.py migrate
   python manage.py runserver
