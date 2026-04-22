from django.urls import path

from . import views


urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    path('', views.dashboard, name='dashboard'),

    path('lecturers/', views.lecturer_list, name='lecturer_list'),
    path('lecturers/add/', views.lecturer_create, name='lecturer_create'),
    path('lecturers/edit/<int:pk>/', views.lecturer_update, name='lecturer_update'),
    path('lecturers/delete/<int:pk>/', views.lecturer_delete, name='lecturer_delete'),

    path('rooms/', views.room_list, name='room_list'),
    path('rooms/add/', views.room_create, name='room_create'),
    path('rooms/edit/<int:pk>/', views.room_update, name='room_update'),
    path('rooms/delete/<int:pk>/', views.room_delete, name='room_delete'),

    path('groups/', views.group_list, name='group_list'),
    path('groups/add/', views.group_create, name='group_create'),
    path('groups/edit/<int:pk>/', views.group_update, name='group_update'),
    path('groups/delete/<int:pk>/', views.group_delete, name='group_delete'),

    path('courses/', views.course_list, name='course_list'),
    path('courses/add/', views.course_create, name='course_create'),
    path('courses/edit/<int:pk>/', views.course_update, name='course_update'),
    path('courses/delete/<int:pk>/', views.course_delete, name='course_delete'),

    path('timeslots/', views.timeslot_list, name='timeslot_list'),
    path('timeslots/add/', views.timeslot_create, name='timeslot_create'),
    path('timeslots/edit/<int:pk>/', views.timeslot_update, name='timeslot_update'),
    path('timeslots/delete/<int:pk>/', views.timeslot_delete, name='timeslot_delete'),

    path('availability/', views.availability_list, name='availability_list'),
    path('availability/add/', views.availability_create, name='availability_create'),
    path('availability/edit/<int:pk>/', views.availability_update, name='availability_update'),
    path('availability/delete/<int:pk>/', views.availability_delete, name='availability_delete'),

    path('rules/', views.rule_list, name='rule_list'),
    path('rules/add/', views.rule_create, name='rule_create'),
    path('rules/edit/<int:pk>/', views.rule_update, name='rule_update'),
    path('rules/delete/<int:pk>/', views.rule_delete, name='rule_delete'),

    path('generate-timetable/', views.generate_timetable, name='generate_timetable'),
    path('timetable/', views.timetable_list, name='timetable_list'),
    path('timetable/add/', views.timetable_entry_create, name='timetable_entry_create'),
    path('timetable/edit/<int:pk>/', views.timetable_entry_update, name='timetable_entry_update'),
    path('timetable/delete/<int:pk>/', views.timetable_entry_delete, name='timetable_entry_delete'),
    path('export-timetable-csv/', views.export_timetable_csv, name='export_timetable_csv'),

    path('conflicts/', views.conflict_list, name='conflict_list'),
    path('detect-conflicts/', views.detect_conflicts, name='detect_conflicts'),
    path('export-conflicts-csv/', views.export_conflicts_csv, name='export_conflicts_csv'),

    path('generation-history/', views.generation_history, name='generation_history'),
    path('set-active-run/<int:pk>/', views.set_active_run, name='set_active_run'),
    path('generation-history/delete/<int:pk>/', views.generation_run_delete, name='generation_run_delete'),

    path('users/', views.user_list, name='user_list'),
    path('users/add/', views.user_create, name='user_create'),
    path('users/edit/<int:pk>/', views.user_update, name='user_update'),
    path('users/delete/<int:pk>/', views.user_delete, name='user_delete'),
    path('audit-logs/', views.audit_log_list, name='audit_log_list'),
]
