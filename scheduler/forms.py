from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import (
    Course,
    Lecturer,
    LecturerAvailability,
    Room,
    Rule,
    StudentGroup,
    TimetableEntry,
    Timeslot,
)


User = get_user_model()


class BaseStyledForm(forms.ModelForm):
    """Apply consistent Bootstrap styling to all model forms."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for _, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs['class'] = 'form-check-input'
            else:
                field.widget.attrs['class'] = 'form-control'


class LecturerForm(BaseStyledForm):
    class Meta:
        model = Lecturer
        fields = '__all__'


class RoomForm(BaseStyledForm):
    class Meta:
        model = Room
        fields = '__all__'


class StudentGroupForm(BaseStyledForm):
    class Meta:
        model = StudentGroup
        fields = '__all__'


class CourseForm(BaseStyledForm):
    class Meta:
        model = Course
        fields = '__all__'


class TimeslotForm(BaseStyledForm):
    class Meta:
        model = Timeslot
        fields = '__all__'
        widgets = {
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')

        # Stop users from creating invalid time ranges.
        if start_time and end_time and start_time >= end_time:
            raise forms.ValidationError('End time must be later than start time.')

        return cleaned_data


class LecturerAvailabilityForm(BaseStyledForm):
    class Meta:
        model = LecturerAvailability
        fields = '__all__'


class RuleForm(BaseStyledForm):
    class Meta:
        model = Rule
        fields = '__all__'


class ManualTimetableEntryForm(BaseStyledForm):
    # Give the administrator an explicit testing switch for conflict scenarios.
    allow_conflict_for_testing = forms.BooleanField(
        required=False,
        help_text='Tick only when you intentionally want to save a conflicting entry for demonstration or testing.',
    )

    class Meta:
        model = TimetableEntry
        fields = ['course', 'room', 'timeslot', 'notes']
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Show only active operational records in the manual scheduling form.
        self.fields['course'].queryset = Course.objects.select_related('lecturer', 'student_group').all().order_by('course_code')
        self.fields['room'].queryset = Room.objects.filter(status='Available').order_by('room_name')
        self.fields['timeslot'].queryset = Timeslot.objects.filter(status='Active').order_by('day', 'start_time')
        self.fields['notes'].required = False
        self.fields['notes'].help_text = 'Optional note explaining why the entry was added or edited manually.'


class UserManagementCreateForm(UserCreationForm):
    """Allow staff users to create new login accounts from the system UI."""

    class Meta:
        model = User
        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
            'is_active',
            'is_staff',
            'is_superuser',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for _, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs['class'] = 'form-check-input'
            else:
                field.widget.attrs['class'] = 'form-control'


class UserManagementUpdateForm(forms.ModelForm):
    """Allow staff users to edit user accounts without forcing a password reset."""

    class Meta:
        model = User
        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
            'is_active',
            'is_staff',
            'is_superuser',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for _, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs['class'] = 'form-check-input'
            else:
                field.widget.attrs['class'] = 'form-control'
