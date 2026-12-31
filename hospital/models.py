import uuid
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.templatetags.static import static
from django.utils import timezone

from . import money

departments = [
    ('Cardiologist', 'Cardiologist'),
    ('Dermatologists', 'Dermatologists'),
    ('Emergency Medicine Specialists', 'Emergency Medicine Specialists'),
    ('Allergists/Immunologists', 'Allergists/Immunologists'),
    ('Anaesthesiologists', 'Anaesthesiologists'),
    ('Colon and Rectal Surgeons', 'Colon and Rectal Surgeons'),
]


# A doctor or patient is a Django user (name, username, password) plus the details below.
class Doctor(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    profile_pic = models.ImageField(upload_to='profile_pic/DoctorProfilePic/', null=True, blank=True)
    address = models.CharField(max_length=40)
    mobile = models.CharField(max_length=20, null=True)
    department = models.CharField(max_length=50, choices=departments, default='Cardiologist')
    # True once an admin has approved the account
    status = models.BooleanField(default=False)
    # who this is in the system the record was imported from, see exchange.py
    externalId = models.CharField(max_length=300, blank=True, db_index=True)

    @property
    def picture_url(self):
        return self.profile_pic.url if self.profile_pic else static('images/doctor.svg')

    @property
    def get_name(self):
        return self.user.first_name + " " + self.user.last_name

    @property
    def get_id(self):
        return self.user.id

    def __str__(self):
        return f"{self.user.first_name} ({self.department})"


class Patient(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    profile_pic = models.ImageField(upload_to='profile_pic/PatientProfilePic/', null=True, blank=True)
    address = models.CharField(max_length=40)
    mobile = models.CharField(max_length=20, null=False)
    symptoms = models.CharField(max_length=100, null=False)
    # the doctor's user number, not the number of the Doctor record
    assignedDoctorId = models.PositiveIntegerField(null=True)
    # set again when an admin approves the patient; the invoice counts the days from here
    admitDate = models.DateField(auto_now_add=True)
    status = models.BooleanField(default=False)
    # who this is in the system the record was imported from, see exchange.py
    externalId = models.CharField(max_length=300, blank=True, db_index=True)

    @property
    def picture_url(self):
        return self.profile_pic.url if self.profile_pic else static('images/patient.svg')

    @property
    def get_name(self):
        return self.user.first_name + " " + self.user.last_name

    @property
    def get_id(self):
        return self.user.id

    def __str__(self):
        return self.user.first_name + " (" + self.symptoms + ")"


# Appointments of one doctor must start at least this long after each other
APPOINTMENT_LENGTH = timedelta(minutes=30)


class Appointment(models.Model):
    # Both are user numbers. The names are copies, so lists still make sense after someone is deleted.
    patientId = models.PositiveIntegerField(null=True)
    doctorId = models.PositiveIntegerField(null=True)
    patientName = models.CharField(max_length=40, null=True)
    doctorName = models.CharField(max_length=40, null=True)
    # the day it was booked
    appointmentDate = models.DateField(auto_now_add=True)
    # empty only for appointments from before iCare had times and some imported ones
    startsAt = models.DateTimeField(null=True, blank=True, db_index=True)
    # when the reminder email went out; empty means not yet
    remindedAt = models.DateTimeField(null=True, blank=True)
    description = models.TextField(max_length=500)
    # True once an admin has approved it
    status = models.BooleanField(default=False)
    externalId = models.CharField(max_length=300, blank=True, db_index=True)

    @classmethod
    def is_taken(cls, doctor_user_id, starts, besides=None):
        """Whether the doctor has another approved appointment around that time."""
        # someone who starts less than 30 minutes earlier or later would overlap
        near = cls.objects.filter(
            status=True,
            doctorId=doctor_user_id,
            startsAt__gt=starts - APPOINTMENT_LENGTH,
            startsAt__lt=starts + APPOINTMENT_LENGTH,
        )
        return near.exclude(pk=besides).exists()


class PatientDischargeDetails(models.Model):
    """An invoice. It copies everything it shows, so later changes never alter it."""

    # the number of the Patient record, unlike in Appointment
    patientId = models.PositiveIntegerField(null=True)
    patientName = models.CharField(max_length=40)
    assignedDoctorName = models.CharField(max_length=40)
    address = models.CharField(max_length=40)
    mobile = models.CharField(max_length=20, null=True)
    symptoms = models.CharField(max_length=100, null=True)

    admitDate = models.DateField(null=False)
    releaseDate = models.DateField(null=False)
    daySpent = models.PositiveIntegerField(null=False)

    # three decimals, because some currencies such as the Kuwaiti dinar have that many
    roomCharge = models.DecimalField(max_digits=16, decimal_places=3)
    medicineCost = models.DecimalField(max_digits=16, decimal_places=3)
    doctorFee = models.DecimalField(max_digits=16, decimal_places=3)
    OtherCharge = models.DecimalField(max_digits=16, decimal_places=3)
    total = models.DecimalField(max_digits=16, decimal_places=3)
    # kept with every invoice, so that changing the website's currency never changes old ones
    currency = models.CharField(max_length=3, default=money.DEFAULT)


class SiteSettings(models.Model):
    """Choices of the site owner. There is only one row."""

    currency = models.CharField(max_length=3, default=money.DEFAULT, choices=money.choices)
    # tells this website's records apart from those of others, see exchange.py
    site_id = models.UUIDField(default=uuid.uuid4, editable=False)
    auto_update = models.BooleanField(default=False)
    update_message = models.CharField(max_length=500, blank=True)
    update_checked = models.DateTimeField(null=True)

    @classmethod
    def get(cls):
        return cls.objects.get_or_create(pk=1)[0]

    @classmethod
    def note_update(cls, message):
        cls.get()
        cls.objects.filter(pk=1).update(update_message=message[:500], update_checked=timezone.now())


@receiver(post_delete, sender=Doctor)
@receiver(post_delete, sender=Patient)
def delete_picture(instance, **kwargs):
    """A deleted person's picture must not stay on the server."""
    if instance.profile_pic:
        # after the commit: if deleting the person fails, the picture is still there
        storage, name = instance.profile_pic.storage, instance.profile_pic.name
        transaction.on_commit(lambda: storage.delete(name))


# Developed By : ASPTechnologies Incorporation
# GitHub: https://github.com/ASPTechInc
