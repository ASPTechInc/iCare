from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from . import models, money


class StrongPasswordMixin:
    """Refuses passwords that are easy to guess. See AUTH_PASSWORD_VALIDATORS in the settings."""

    def _post_clean(self):
        super()._post_clean()  # fills in the name and username the password must not resemble
        for field in ('password', 'new_password'):
            password = self.cleaned_data.get(field)
            if password:
                try:
                    validate_password(password, self.instance)
                except forms.ValidationError as error:
                    self.add_error(field, error)


# for admin signup
class AdminSignupForm(StrongPasswordMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'username', 'password']
        widgets = {'password': forms.PasswordInput()}


# The login part of a doctor's sign-up. DoctorForm has the rest; pages show both as one form.
class DoctorUserForm(StrongPasswordMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'username', 'password']
        widgets = {'password': forms.PasswordInput()}


class DoctorForm(forms.ModelForm):
    class Meta:
        model = models.Doctor
        # never add 'status' (approved): the public sign-up page uses this form
        fields = ['address', 'mobile', 'department', 'profile_pic']
        widgets = {'profile_pic': forms.FileInput(attrs={'accept': 'image/*'})}


# The same for patients, together with PatientForm
class PatientUserForm(StrongPasswordMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'username', 'password']
        widgets = {'password': forms.PasswordInput()}


class PatientForm(forms.ModelForm):
    # A list of approved doctors, shown as Doctor.__str__ writes them. Not part of the model form,
    # because the patient's record keeps only the doctor's user number: the view fills that in.
    assignedDoctorId = forms.ModelChoiceField(
        queryset=models.Doctor.objects.all().filter(status=True),
        empty_label="Name and Department",
        to_field_name="user_id",
    )

    class Meta:
        model = models.Patient
        # never add 'status' (approved): the public sign-up page uses this form
        fields = ['address', 'mobile', 'symptoms', 'profile_pic']
        widgets = {'profile_pic': forms.FileInput(attrs={'accept': 'image/*'})}


class AppointmentTimeMixin:
    """A time in the future at which the doctor is free."""

    def clean_startsAt(self):
        starts = self.cleaned_data['startsAt']
        if starts <= timezone.now():
            raise forms.ValidationError('Choose a time in the future.')
        return starts

    def clean(self):
        data = super().clean()
        doctor = data.get('doctorId')
        # when only the time changes there is no doctor field, so use the appointment's own doctor
        doctor_user_id = doctor.user_id if doctor else self.instance.doctorId
        starts = data.get('startsAt')
        if starts and doctor_user_id and models.Appointment.is_taken(doctor_user_id, starts, besides=self.instance.pk):
            self.add_error('startsAt', 'The doctor already has an appointment around that time. Choose another.')
        return data


def time_field():
    # browsers show a date and time picker and need the value in exactly this format
    return forms.DateTimeField(
        label='Date and time', widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M')
    )


class AppointmentForm(AppointmentTimeMixin, forms.ModelForm):
    startsAt = time_field()
    doctorId = forms.ModelChoiceField(
        queryset=models.Doctor.objects.all().filter(status=True),
        empty_label="Doctor Name and Department",
        to_field_name="user_id",
    )
    patientId = forms.ModelChoiceField(
        queryset=models.Patient.objects.all().filter(status=True),
        empty_label="Patient Name and Symptoms",
        to_field_name="user_id",
    )

    class Meta:
        model = models.Appointment
        fields = ['description', 'startsAt']


class PatientAppointmentForm(AppointmentTimeMixin, forms.ModelForm):
    startsAt = time_field()
    doctorId = forms.ModelChoiceField(
        queryset=models.Doctor.objects.all().filter(status=True),
        empty_label="Doctor Name and Department",
        to_field_name="user_id",
    )

    class Meta:
        model = models.Appointment
        fields = ['description', 'startsAt']


class AppointmentTimeForm(AppointmentTimeMixin, forms.ModelForm):
    startsAt = time_field()

    class Meta:
        model = models.Appointment
        fields = ['startsAt']


# An admin editing someone's account. An empty password keeps the current one.
class UserUpdateForm(StrongPasswordMixin, forms.ModelForm):
    new_password = forms.CharField(required=False, widget=forms.PasswordInput(), label='New password')

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'username']

    def save(self, commit=True):
        if self.cleaned_data['new_password']:
            self.instance.set_password(self.cleaned_data['new_password'])
        return super().save(commit)


# the charges an admin types in when discharging a patient
class DischargeForm(forms.Form):
    def __init__(self, *args, currency, **kwargs):
        super().__init__(*args, **kwargs)
        # made here, because the number of decimals depends on the currency
        for name, label in (
            ('roomCharge', 'Room charge'),
            ('doctorFee', "Doctor's fee"),
            ('medicineCost', 'Medicine cost'),
            ('OtherCharge', 'Other charges'),
        ):
            field = forms.DecimalField(
                label=label, min_value=0, max_value=1_000_000_000, decimal_places=money.decimals(currency)
            )
            field.widget.attrs.update({'placeholder': currency, 'aria-label': f'{label} in {currency}'})
            self.fields[name] = field


class CurrencyForm(forms.ModelForm):
    class Meta:
        model = models.SiteSettings
        fields = ['currency']


# where someone wants their appointment reminders
class EmailForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['email']


class ExchangeForm(forms.Form):
    file = forms.FileField(label='HL7 file', widget=forms.FileInput(attrs={'accept': '.json,.hl7,.txt'}))


class ImportForm(forms.Form):
    file = forms.FileField(label='Backup file', widget=forms.FileInput(attrs={'accept': '.backup'}))


# for contact us page
class ContactusForm(forms.Form):
    Name = forms.CharField(max_length=30)
    Email = forms.EmailField()
    Message = forms.CharField(max_length=500, widget=forms.Textarea(attrs={'rows': 3, 'cols': 30}))


# Developed By : ASPTechnologies Incorporation
# GitHub: https://github.com/ASPTechInc
