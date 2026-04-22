from datetime import time

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import Conflict, Course, GenerationRun, Lecturer, Room, StudentGroup, TimetableEntry, Timeslot
from .views import detect_conflicts_for_run, is_lecturer_available


User = get_user_model()


class SchedulerWorkflowTests(TestCase):
    def setUp(self):
        # Create a staff user for authenticated interface tests.
        self.user = User.objects.create_user(
            username='adminuser',
            password='StrongPass123!',
            is_staff=True,
            is_superuser=True,
        )
        self.client = Client()
        self.client.login(username='adminuser', password='StrongPass123!')

        # Create the minimum scheduling data used by several tests.
        self.lecturer = Lecturer.objects.create(
            lecturer_name='Dr Test Lecturer',
            staff_id='STF001',
            department='Computing',
        )
        self.group = StudentGroup.objects.create(
            group_name='MSc IT',
            level='Postgraduate',
            department='Computing',
            size=40,
            academic_year='2025/2026',
        )
        self.room = Room.objects.create(
            room_name='Lab A',
            room_code='LAB-A',
            capacity=45,
            room_type='Classroom',
        )
        self.course = Course.objects.create(
            course_code='COMP7001',
            course_title='Scheduling Systems',
            sessions_per_week=1,
            lecturer=self.lecturer,
            student_group=self.group,
            preferred_room_type='Classroom',
        )
        self.timeslot = Timeslot.objects.create(
            day='Monday',
            start_time=time(9, 0),
            end_time=time(11, 0),
            slot_label='Morning Slot',
        )

    def test_lecturer_defaults_to_available_when_no_availability_row_exists(self):
        # The updated logic should treat missing availability data as available.
        self.assertTrue(is_lecturer_available(self.lecturer, self.timeslot))

    def test_generate_timetable_creates_entries_and_marks_valid_run_active(self):
        response = self.client.get(reverse('generate_timetable'))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(TimetableEntry.objects.exists())

        latest_run = GenerationRun.objects.latest('created_at')
        self.assertEqual(latest_run.run_status, 'Valid')
        self.assertTrue(latest_run.is_active)
        self.assertEqual(latest_run.total_conflicts, 0)

    def test_generated_run_with_hard_conflicts_is_blocked_and_previous_active_run_stays_active(self):
        # Seed one already-published run so we can verify that a blocked run does not replace it.
        published_run = GenerationRun.objects.create(
            run_name='Published Run',
            run_status='Valid',
            is_active=True,
        )

        # Make the only available room too small so the generator produces incomplete scheduling.
        self.room.capacity = 10
        self.room.save(update_fields=['capacity'])

        response = self.client.get(reverse('generate_timetable'))
        self.assertEqual(response.status_code, 302)

        blocked_run = GenerationRun.objects.exclude(pk=published_run.pk).latest('created_at')
        self.assertEqual(blocked_run.run_status, 'Blocked')
        self.assertFalse(blocked_run.is_active)
        self.assertGreaterEqual(blocked_run.total_conflicts, 1)
        self.assertTrue(Conflict.objects.filter(generation_run=blocked_run, conflict_type='Incomplete Scheduling').exists())

        published_run.refresh_from_db()
        self.assertTrue(published_run.is_active)
        self.assertEqual(published_run.run_status, 'Valid')

    def test_manual_conflict_creation_is_detected(self):
        run = GenerationRun.objects.create(run_name='Manual Run', run_status='Valid', is_active=True)

        first_entry = TimetableEntry.objects.create(
            generation_run=run,
            course=self.course,
            lecturer=self.lecturer,
            room=self.room,
            student_group=self.group,
            timeslot=self.timeslot,
            generation_status='Edited',
            entry_source='Manual',
        )

        second_course = Course.objects.create(
            course_code='COMP7002',
            course_title='Conflict Testing',
            sessions_per_week=1,
            lecturer=self.lecturer,
            student_group=self.group,
            preferred_room_type='Classroom',
        )

        TimetableEntry.objects.create(
            generation_run=run,
            course=second_course,
            lecturer=self.lecturer,
            room=self.room,
            student_group=self.group,
            timeslot=self.timeslot,
            generation_status='Edited',
            entry_source='Manual',
        )

        total_conflicts = detect_conflicts_for_run(run)
        self.assertGreaterEqual(total_conflicts, 1)
        self.assertTrue(first_entry.generation_run.conflicts.exists())

    def test_blocked_run_cannot_be_activated(self):
        blocked_run = GenerationRun.objects.create(
            run_name='Blocked Run',
            run_status='Blocked',
            is_active=False,
        )

        response = self.client.get(reverse('set_active_run', args=[blocked_run.pk]), follow=True)
        self.assertEqual(response.status_code, 200)
        blocked_run.refresh_from_db()
        self.assertFalse(blocked_run.is_active)
        self.assertContains(response, 'cannot be activated')


    def test_non_active_generation_run_can_be_deleted(self):
        deletable_run = GenerationRun.objects.create(
            run_name='Old Run',
            run_status='Blocked',
            is_active=False,
        )
        response = self.client.post(reverse('generation_run_delete', args=[deletable_run.pk]), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(GenerationRun.objects.filter(pk=deletable_run.pk).exists())
        self.assertContains(response, 'deleted successfully')

    def test_deleting_entry_from_non_active_run_marks_run_draft(self):
        run = GenerationRun.objects.create(run_name='Review Run', run_status='Valid', is_active=False)
        entry = TimetableEntry.objects.create(
            generation_run=run,
            course=self.course,
            lecturer=self.lecturer,
            room=self.room,
            student_group=self.group,
            timeslot=self.timeslot,
            generation_status='Scheduled',
            entry_source='Automatic',
        )
        Conflict.objects.create(
            generation_run=run,
            timetable_entry=entry,
            conflict_type='Capacity Conflict',
            description='Old snapshot conflict.',
            recommended_action='Revalidate the run.',
            severity='Medium',
            status='Open',
        )
        run.total_entries = 1
        run.total_conflicts = 1
        run.save(update_fields=['total_entries', 'total_conflicts'])

        response = self.client.post(reverse('timetable_entry_delete', args=[entry.pk]), follow=True)
        self.assertEqual(response.status_code, 200)
        run.refresh_from_db()
        self.assertEqual(run.run_status, 'Draft')
        self.assertEqual(run.total_entries, 0)
        self.assertEqual(run.total_conflicts, 0)
        self.assertFalse(run.conflicts.exists())
        self.assertFalse(TimetableEntry.objects.filter(pk=entry.pk).exists())

    def test_user_management_page_is_accessible_to_staff(self):
        response = self.client.get(reverse('user_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'User Management')
