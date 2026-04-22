from django.db import migrations, models


def populate_run_status(apps, schema_editor):
    GenerationRun = apps.get_model('scheduler', 'GenerationRun')
    for run in GenerationRun.objects.all():
        if run.total_conflicts > 0 or run.unscheduled_sessions > 0:
            run.run_status = 'Blocked'
            run.is_active = False
        else:
            run.run_status = 'Valid'
        run.save(update_fields=['run_status', 'is_active'])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('scheduler', '0003_timetableentry_entry_source_timetableentry_notes_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='generationrun',
            name='run_status',
            field=models.CharField(
                choices=[('Draft', 'Draft'), ('Valid', 'Valid'), ('Blocked', 'Blocked/Invalid')],
                default='Draft',
                max_length=20,
            ),
        ),
        migrations.RunPython(populate_run_status, noop_reverse),
    ]
