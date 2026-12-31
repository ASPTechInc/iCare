import io
import logging
import os
import tempfile
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import Group
from django.contrib.auth.views import PasswordChangeView
from django.core.files.storage import default_storage
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import F, Q
from django.forms import model_to_dict
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render, reverse
from django.template.loader import get_template
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST
from xhtml2pdf import pisa

from . import backup, documents, exchange, fhir, forms, hl7v2, models, money, reminders

logger = logging.getLogger(__name__)

# Appointments in order of time, with those that have none at the end
SOONEST = F('startsAt').asc(nulls_last=True)

# The pages of the website. Each view checks who is asking, then reads or changes the records.
# The addresses that lead here are in iCare/urls.py.


def home_view(request):
    if request.user.is_authenticated:
        return HttpResponseRedirect('afterlogin')
    return render(request, 'hospital/index.html')


# for showing signup/login button for admin(by sumit)
def adminclick_view(request):
    if request.user.is_authenticated:
        return HttpResponseRedirect('afterlogin')
    return render(request, 'hospital/adminclick.html')


# for showing signup/login button for doctor(by sumit)
def doctorclick_view(request):
    if request.user.is_authenticated:
        return HttpResponseRedirect('afterlogin')
    return render(request, 'hospital/doctorclick.html')


# for showing signup/login button for patient(by sumit)
def patientclick_view(request):
    if request.user.is_authenticated:
        return HttpResponseRedirect('afterlogin')
    return render(request, 'hospital/patientclick.html')


# -----------for checking user is doctor , patient or admin(by sumit)
# Superusers count as admins, so the first account can use the website straight away.
def is_admin(user):
    return user.is_superuser or user.groups.filter(name='ADMIN').exists()


def is_doctor(user):
    return user.groups.filter(name='DOCTOR').exists()


def is_patient(user):
    return user.groups.filter(name='PATIENT').exists()


# Doctor and patient pages use these, so nobody can skip approval by typing a page's address.
# Anyone refused goes to 'afterlogin', which shows the waiting page or their dashboard.
def is_approved_doctor(user):
    return is_doctor(user) and models.Doctor.objects.filter(user_id=user.id, status=True).exists()


def is_approved_patient(user):
    return is_patient(user) and models.Patient.objects.filter(user_id=user.id, status=True).exists()


# Only an existing admin can add another. The first one is made with `manage.py createsuperuser`.
@login_required(login_url='adminlogin')
@user_passes_test(is_admin, login_url='adminlogin')
def admin_signup_view(request):
    form = forms.AdminSignupForm()
    if request.method == 'POST':
        form = forms.AdminSignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            user.set_password(user.password)
            user.save()
            my_admin_group = Group.objects.get_or_create(name='ADMIN')
            my_admin_group[0].user_set.add(user)
            return redirect('admin-dashboard')
    return render(request, 'hospital/adminsignup.html', {'form': form})


def create_account(userForm, profileForm, group, approved):
    """Save a new doctor or patient with their user account. Returns False if a form has errors."""
    # & and not "and": both forms are checked, so the page shows every mistake at once
    if not (userForm.is_valid() & profileForm.is_valid()):
        return False
    # all or nothing: never leave a user behind without a profile
    with transaction.atomic():
        user = userForm.save(commit=False)
        user.set_password(userForm.cleaned_data['password'])
        user.save()
        user.groups.add(Group.objects.get_or_create(name=group)[0])
        profile = profileForm.save(commit=False)
        profile.user = user
        profile.status = approved
        # only patients have a doctor; the form gives the doctor, the record keeps their user number
        if 'assignedDoctorId' in profileForm.cleaned_data:
            profile.assignedDoctorId = profileForm.cleaned_data['assignedDoctorId'].user_id
        profile.save()
    return True


# Anyone can sign up as a doctor or patient, but nothing opens for them until an admin approves it.
def doctor_signup_view(request):
    userForm = forms.DoctorUserForm(request.POST or None)
    doctorForm = forms.DoctorForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and create_account(userForm, doctorForm, 'DOCTOR', approved=False):
        return redirect('doctorlogin')
    return render(request, 'hospital/doctorsignup.html', {'userForm': userForm, 'doctorForm': doctorForm})


def patient_signup_view(request):
    userForm = forms.PatientUserForm(request.POST or None)
    patientForm = forms.PatientForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and create_account(userForm, patientForm, 'PATIENT', approved=False):
        return redirect('patientlogin')
    return render(request, 'hospital/patientsignup.html', {'userForm': userForm, 'patientForm': patientForm})


# ---------AFTER ENTERING CREDENTIALS WE CHECK WHETHER USERNAME AND PASSWORD IS OF ADMIN,DOCTOR OR PATIENT
def afterlogin_view(request):
    if is_admin(request.user):
        return redirect('admin-dashboard')
    elif is_doctor(request.user):
        accountapproval = models.Doctor.objects.all().filter(user_id=request.user.id, status=True)
        if accountapproval:
            return redirect('doctor-dashboard')
        else:
            return render(request, 'hospital/doctor_wait_for_approval.html')
    elif is_patient(request.user):
        accountapproval = models.Patient.objects.all().filter(user_id=request.user.id, status=True)
        if accountapproval:
            return redirect('patient-dashboard')
        else:
            return render(request, 'hospital/patient_wait_for_approval.html')
    # logged out or an account without a role
    return redirect('my-account' if request.user.is_authenticated else '/')


# ---------------------------------------------------------------------------------
# ------------------------ ADMIN RELATED VIEWS START ------------------------------
# ---------------------------------------------------------------------------------
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_dashboard_view(request):
    # for both table in admin dashboard
    doctors = models.Doctor.objects.select_related('user').order_by('-id')
    patients = models.Patient.objects.select_related('user').order_by('-id')
    # for three cards
    doctorcount = models.Doctor.objects.all().filter(status=True).count()
    pendingdoctorcount = models.Doctor.objects.all().filter(status=False).count()

    patientcount = models.Patient.objects.all().filter(status=True).count()
    pendingpatientcount = models.Patient.objects.all().filter(status=False).count()

    appointmentcount = models.Appointment.objects.all().filter(status=True).count()
    pendingappointmentcount = models.Appointment.objects.all().filter(status=False).count()
    mydict = {
        'doctors': doctors,
        'patients': patients,
        'doctorcount': doctorcount,
        'pendingdoctorcount': pendingdoctorcount,
        'patientcount': patientcount,
        'pendingpatientcount': pendingpatientcount,
        'appointmentcount': appointmentcount,
        'pendingappointmentcount': pendingappointmentcount,
    }
    return render(request, 'hospital/admin_dashboard.html', context=mydict)


# this view for sidebar click on admin page
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_doctor_view(request):
    return render(request, 'hospital/admin_doctor.html')


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_view_doctor_view(request):
    doctors = models.Doctor.objects.select_related('user').filter(status=True)
    return render(request, 'hospital/admin_view_doctor.html', {'doctors': doctors})


@require_POST
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def delete_doctor_from_hospital_view(request, pk):
    # deleting the user deletes the doctor too
    get_object_or_404(models.Doctor, id=pk).user.delete()
    return redirect('admin-view-doctor')


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def update_doctor_view(request, pk):
    doctor = get_object_or_404(models.Doctor, id=pk)
    userForm = forms.UserUpdateForm(request.POST or None, instance=doctor.user)
    doctorForm = forms.DoctorForm(request.POST or None, request.FILES or None, instance=doctor)
    # no change to the status here: updating someone does not approve them
    if request.method == 'POST' and userForm.is_valid() & doctorForm.is_valid():
        userForm.save()
        doctorForm.save()
        return redirect('admin-view-doctor')
    return render(request, 'hospital/admin_update_doctor.html', {'userForm': userForm, 'doctorForm': doctorForm})


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_add_doctor_view(request):
    userForm = forms.DoctorUserForm(request.POST or None)
    doctorForm = forms.DoctorForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and create_account(userForm, doctorForm, 'DOCTOR', approved=True):
        return redirect('admin-view-doctor')
    return render(request, 'hospital/admin_add_doctor.html', {'userForm': userForm, 'doctorForm': doctorForm})


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_approve_doctor_view(request):
    # those whose approval are needed
    doctors = models.Doctor.objects.select_related('user').filter(status=False)
    return render(request, 'hospital/admin_approve_doctor.html', {'doctors': doctors})


@require_POST
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def approve_doctor_view(request, pk):
    doctor = get_object_or_404(models.Doctor, id=pk)
    doctor.status = True
    doctor.save()
    return redirect('admin-approve-doctor')


@require_POST
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def reject_doctor_view(request, pk):
    # deleting the user deletes the doctor too
    get_object_or_404(models.Doctor, id=pk).user.delete()
    return redirect('admin-approve-doctor')


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_view_doctor_specialisation_view(request):
    doctors = models.Doctor.objects.select_related('user').filter(status=True)
    return render(request, 'hospital/admin_view_doctor_Specialisation.html', {'doctors': doctors})


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_patient_view(request):
    return render(request, 'hospital/admin_patient.html')


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_view_patient_view(request):
    patients = models.Patient.objects.select_related('user').filter(status=True)
    return render(request, 'hospital/admin_view_patient.html', {'patients': patients})


@require_POST
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def delete_patient_from_hospital_view(request, pk):
    # deleting the user deletes the patient too
    get_object_or_404(models.Patient, id=pk).user.delete()
    return redirect('admin-view-patient')


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def update_patient_view(request, pk):
    patient = get_object_or_404(models.Patient, id=pk)
    userForm = forms.UserUpdateForm(request.POST or None, instance=patient.user)
    patientForm = forms.PatientForm(
        request.POST or None,
        request.FILES or None,
        instance=patient,
        # not a field of the model, so the form cannot find the current doctor by itself
        initial={'assignedDoctorId': patient.assignedDoctorId},
    )
    if request.method == 'POST' and userForm.is_valid() & patientForm.is_valid():
        userForm.save()
        patient = patientForm.save(commit=False)
        patient.assignedDoctorId = patientForm.cleaned_data['assignedDoctorId'].user_id
        patient.save()
        return redirect('admin-view-patient')
    return render(request, 'hospital/admin_update_patient.html', {'userForm': userForm, 'patientForm': patientForm})


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_add_patient_view(request):
    userForm = forms.PatientUserForm(request.POST or None)
    patientForm = forms.PatientForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and create_account(userForm, patientForm, 'PATIENT', approved=True):
        return redirect('admin-view-patient')
    return render(request, 'hospital/admin_add_patient.html', {'userForm': userForm, 'patientForm': patientForm})


# ------------------FOR APPROVING PATIENT BY ADMIN----------------------
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_approve_patient_view(request):
    # those whose approval are needed
    patients = models.Patient.objects.select_related('user').filter(status=False)
    return render(request, 'hospital/admin_approve_patient.html', {'patients': patients})


@require_POST
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def approve_patient_view(request, pk):
    patient = get_object_or_404(models.Patient, id=pk)
    # pressing the button twice must not restart the days on the invoice
    if not patient.status:
        patient.status = True
        patient.admitDate = date.today()
        patient.save()
    return redirect('admin-approve-patient')


@require_POST
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def reject_patient_view(request, pk):
    # deleting the user deletes the patient too
    get_object_or_404(models.Patient, id=pk).user.delete()
    return redirect('admin-approve-patient')


# --------------------- FOR DISCHARGING PATIENT BY ADMIN START-------------------------
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_discharge_patient_view(request):
    patients = models.Patient.objects.select_related('user').filter(status=True)
    return render(request, 'hospital/admin_discharge_patient.html', {'patients': patients})


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def discharge_patient_view(request, pk):
    patient = get_object_or_404(models.Patient, id=pk)
    days = (date.today() - patient.admitDate).days
    doctor = models.User.objects.filter(id=patient.assignedDoctorId).first()
    doctorName = doctor.first_name if doctor else ''  # the doctor may have been deleted
    currency = models.SiteSettings.get().currency
    form = forms.DischargeForm(request.POST or None, currency=currency)
    patientDict = {
        'patientId': pk,
        'name': patient.get_name,
        'mobile': patient.mobile,
        'address': patient.address,
        'symptoms': patient.symptoms,
        'admitDate': patient.admitDate,
        'todayDate': date.today(),
        'day': days,
        'assignedDoctorName': doctorName,
        'form': form,
        'currency': currency,
    }
    if request.method == 'POST' and form.is_valid():
        # the room is charged per day, everything else once
        charges = {**form.cleaned_data, 'roomCharge': form.cleaned_data['roomCharge'] * days}
        charges['total'] = sum(charges.values())
        # copies the details, so the invoice stays the same when the patient's record changes
        models.PatientDischargeDetails.objects.create(
            patientId=pk,
            patientName=patient.get_name,
            assignedDoctorName=doctorName,
            address=patient.address,
            mobile=patient.mobile,
            symptoms=patient.symptoms,
            admitDate=patient.admitDate,
            releaseDate=date.today(),
            daySpent=days,
            currency=currency,
            **charges,
        )
        return render(request, 'hospital/patient_final_bill.html', context={**patientDict, **charges})
    return render(request, 'hospital/patient_generate_bill.html', context=patientDict)


# --------------for discharge patient bill (pdf) download and printing


def render_to_pdf(template_src, context_dict):
    # the PDF maker reads fonts from the disk, not from the website
    fonts = os.path.join(settings.STATIC_DIR, 'vendor', 'noto')
    html = get_template(template_src).render({**context_dict, 'font_folder': fonts})
    result = io.BytesIO()
    pdf = pisa.pisaDocument(io.BytesIO(html.encode('utf-8')), result, encoding='utf-8')
    if pdf.err:
        return HttpResponse('The invoice could not be created.', status=500)
    return HttpResponse(result.getvalue(), content_type='application/pdf')


# Admins can download any invoice, patients only theirs. Anyone else gets "not found",
# the same as for an invoice that does not exist, so numbers cannot be guessed.
@login_required(login_url='patientlogin')
def download_pdf_view(request, pk):
    if not is_admin(request.user) and not models.Patient.objects.filter(id=pk, user=request.user).exists():
        raise Http404
    # someone can be discharged more than once: use the latest
    dischargeDetails = models.PatientDischargeDetails.objects.all().filter(patientId=pk).order_by('-id')[:1]
    if not dischargeDetails:
        raise Http404
    dict = {
        'patientName': dischargeDetails[0].patientName,
        'assignedDoctorName': dischargeDetails[0].assignedDoctorName,
        'address': dischargeDetails[0].address,
        'mobile': dischargeDetails[0].mobile,
        'symptoms': dischargeDetails[0].symptoms,
        'admitDate': dischargeDetails[0].admitDate,
        'releaseDate': dischargeDetails[0].releaseDate,
        'daySpent': dischargeDetails[0].daySpent,
        'medicineCost': dischargeDetails[0].medicineCost,
        'roomCharge': dischargeDetails[0].roomCharge,
        'doctorFee': dischargeDetails[0].doctorFee,
        'OtherCharge': dischargeDetails[0].OtherCharge,
        'total': dischargeDetails[0].total,
        'currency': dischargeDetails[0].currency,
    }
    return render_to_pdf('hospital/download_bill.html', dict)


# -----------------APPOINTMENT START--------------------------------------------------------------------
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_appointment_view(request):
    return render(request, 'hospital/admin_appointment.html')


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_view_appointment_view(request):
    appointments = models.Appointment.objects.filter(status=True).order_by(SOONEST)
    return render(request, 'hospital/admin_view_appointment.html', {'appointments': appointments})


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_add_appointment_view(request):
    appointmentForm = forms.AppointmentForm(request.POST or None)
    if request.method == 'POST' and appointmentForm.is_valid():
        doctor = appointmentForm.cleaned_data['doctorId'].user
        patient = appointmentForm.cleaned_data['patientId'].user
        appointment = appointmentForm.save(commit=False)
        appointment.doctorId = doctor.id
        appointment.patientId = patient.id
        appointment.doctorName = doctor.first_name
        appointment.patientName = patient.first_name
        appointment.status = True
        appointment.save()
        return redirect('admin-view-appointment')
    return render(request, 'hospital/admin_add_appointment.html', {'appointmentForm': appointmentForm})


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def admin_approve_appointment_view(request):
    # those whose approval are needed
    appointments = models.Appointment.objects.filter(status=False).order_by(SOONEST)
    return render(request, 'hospital/admin_approve_appointment.html', {'appointments': appointments})


@require_POST
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def approve_appointment_view(request, pk):
    appointment = get_object_or_404(models.Appointment, id=pk)
    # two patients may have asked for the same time; only the first approval goes through
    if appointment.startsAt and models.Appointment.is_taken(appointment.doctorId, appointment.startsAt, besides=pk):
        messages.error(request, 'The doctor already has an appointment around that time. Change the time first.')
    else:
        appointment.status = True
        appointment.save()
    return redirect('admin-approve-appointment')


@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def update_appointment_view(request, pk):
    appointment = get_object_or_404(models.Appointment, id=pk)
    form = forms.AppointmentTimeForm(request.POST or None, instance=appointment)
    if request.method == 'POST' and form.is_valid():
        appointment = form.save(commit=False)
        appointment.remindedAt = None  # remind people of the new time
        appointment.save()
        return redirect('admin-view-appointment' if appointment.status else 'admin-approve-appointment')
    return render(request, 'hospital/admin_update_appointment.html', {'form': form, 'appointment': appointment})


# For the calendar on a phone or computer
@login_required(login_url='patientlogin')
def appointment_calendar_view(request, pk):
    appointment = get_object_or_404(models.Appointment, id=pk, status=True, startsAt__isnull=False)
    # each side sees the other's name; for anyone else the appointment does not exist
    if request.user.id == appointment.patientId:
        other = f'Dr {appointment.doctorName}'
    elif request.user.id == appointment.doctorId and is_approved_doctor(request.user):
        other = appointment.patientName
    else:
        raise Http404
    response = HttpResponse(reminders.calendar_file(appointment, other), content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="appointment.ics"'
    response['Cache-Control'] = 'no-store'
    return response


@require_POST
@login_required(login_url='adminlogin')
@user_passes_test(is_admin)
def reject_appointment_view(request, pk):
    get_object_or_404(models.Appointment, id=pk).delete()
    return redirect('admin-approve-appointment')


# ---------------------------------------------------------------------------------
# ------------------------ ADMIN RELATED VIEWS END ------------------------------
# ---------------------------------------------------------------------------------


# ---------------------------------------------------------------------------------
# ------------------------ DOCTOR RELATED VIEWS START ------------------------------
# ---------------------------------------------------------------------------------
def discharges_of(doctor_user):
    """Discharge records of the patients assigned to this doctor.

    Records hold only the doctor's first name, so the patient's assigned doctor is checked too:
    otherwise doctors with the same first name would see each other's patients.
    """
    patients = models.Patient.objects.filter(assignedDoctorId=doctor_user.id).values('id')
    return models.PatientDischargeDetails.objects.filter(
        assignedDoctorName=doctor_user.first_name, patientId__in=patients
    )


def appointments_of(doctor_user):
    """This doctor's approved appointments, soonest first, each paired with its patient."""
    appointments = list(models.Appointment.objects.filter(status=True, doctorId=doctor_user.id).order_by(SOONEST))
    # one query for all patients instead of one per appointment
    patients = {
        p.user_id: p
        for p in models.Patient.objects.filter(status=True, user_id__in=[a.patientId for a in appointments])
    }
    return [(a, patients[a.patientId]) for a in appointments if a.patientId in patients]


@login_required(login_url='doctorlogin')
@user_passes_test(is_approved_doctor, login_url='afterlogin')
def doctor_dashboard_view(request):
    mydict = {
        # for three cards
        'patientcount': models.Patient.objects.filter(status=True, assignedDoctorId=request.user.id).count(),
        'appointmentcount': models.Appointment.objects.filter(status=True, doctorId=request.user.id).count(),
        'patientdischarged': discharges_of(request.user).count(),
        # for table in doctor dashboard
        'appointments': appointments_of(request.user),
        'upcoming': reminders.upcoming(doctorId=request.user.id),
        # for profile picture of doctor in sidebar
        'doctor': request.user.doctor,
    }
    return render(request, 'hospital/doctor_dashboard.html', context=mydict)


@login_required(login_url='doctorlogin')
@user_passes_test(is_approved_doctor, login_url='afterlogin')
def doctor_patient_view(request):
    mydict = {
        # for profile picture of doctor in sidebar
        'doctor': models.Doctor.objects.get(user_id=request.user.id),
    }
    return render(request, 'hospital/doctor_patient.html', context=mydict)


@login_required(login_url='doctorlogin')
@user_passes_test(is_approved_doctor, login_url='afterlogin')
def doctor_view_patient_view(request):
    patients = models.Patient.objects.all().filter(status=True, assignedDoctorId=request.user.id)
    # for profile picture of doctor in sidebar
    doctor = models.Doctor.objects.get(user_id=request.user.id)
    return render(request, 'hospital/doctor_view_patient.html', {'patients': patients, 'doctor': doctor})


@login_required(login_url='doctorlogin')
@user_passes_test(is_approved_doctor, login_url='afterlogin')
def search_view(request):
    # for profile picture of doctor in sidebar
    doctor = models.Doctor.objects.get(user_id=request.user.id)
    # what was typed in the search box; without it, everyone is listed
    query = request.GET.get('query', '')
    patients = (
        models.Patient.objects.all()
        .filter(status=True, assignedDoctorId=request.user.id)
        .filter(Q(symptoms__icontains=query) | Q(user__first_name__icontains=query))
    )
    return render(request, 'hospital/doctor_view_patient.html', {'patients': patients, 'doctor': doctor})


@login_required(login_url='doctorlogin')
@user_passes_test(is_approved_doctor, login_url='afterlogin')
def doctor_view_discharge_patient_view(request):
    return render(
        request,
        'hospital/doctor_view_discharge_patient.html',
        {'dischargedpatients': discharges_of(request.user), 'doctor': request.user.doctor},
    )


@login_required(login_url='doctorlogin')
@user_passes_test(is_approved_doctor, login_url='afterlogin')
def doctor_appointment_view(request):
    # for profile picture of doctor in sidebar
    doctor = models.Doctor.objects.get(user_id=request.user.id)
    return render(request, 'hospital/doctor_appointment.html', {'doctor': doctor})


@login_required(login_url='doctorlogin')
@user_passes_test(is_approved_doctor, login_url='afterlogin')
def doctor_view_appointment_view(request):
    return render(
        request,
        'hospital/doctor_view_appointment.html',
        {'appointments': appointments_of(request.user), 'doctor': request.user.doctor},
    )


@login_required(login_url='doctorlogin')
@user_passes_test(is_approved_doctor, login_url='afterlogin')
def doctor_delete_appointment_view(request):
    return render(
        request,
        'hospital/doctor_delete_appointment.html',
        {'appointments': appointments_of(request.user), 'doctor': request.user.doctor},
    )


@require_POST
@login_required(login_url='doctorlogin')
@user_passes_test(is_approved_doctor, login_url='afterlogin')
def delete_appointment_view(request, pk):
    # doctors can delete only their appointments
    get_object_or_404(models.Appointment, id=pk, doctorId=request.user.id).delete()
    return redirect('doctor-delete-appointment')


# ---------------------------------------------------------------------------------
# ------------------------ DOCTOR RELATED VIEWS END ------------------------------
# ---------------------------------------------------------------------------------


# ---------------------------------------------------------------------------------
# ------------------------ PATIENT RELATED VIEWS START ------------------------------
# ---------------------------------------------------------------------------------
@login_required(login_url='patientlogin')
@user_passes_test(is_approved_patient, login_url='afterlogin')
def patient_dashboard_view(request):
    patient = request.user.patient
    # the doctor may have left the hospital
    doctor = models.Doctor.objects.filter(user_id=patient.assignedDoctorId).select_related('user').first()
    mydict = {
        'patient': patient,
        'doctorName': doctor.get_name if doctor else 'Not assigned',
        'doctorMobile': doctor.mobile if doctor else '-',
        'doctorAddress': doctor.address if doctor else '-',
        'symptoms': patient.symptoms,
        'doctorDepartment': doctor.department if doctor else '-',
        'admitDate': patient.admitDate,
        'upcoming': reminders.upcoming(patientId=request.user.id),
    }
    return render(request, 'hospital/patient_dashboard.html', context=mydict)


@login_required(login_url='patientlogin')
@user_passes_test(is_approved_patient, login_url='afterlogin')
def patient_appointment_view(request):
    # for profile picture of patient in sidebar
    patient = models.Patient.objects.get(user_id=request.user.id)
    return render(request, 'hospital/patient_appointment.html', {'patient': patient})


@login_required(login_url='patientlogin')
@user_passes_test(is_approved_patient, login_url='afterlogin')
def patient_book_appointment_view(request):
    appointmentForm = forms.PatientAppointmentForm(request.POST or None)
    if request.method == 'POST' and appointmentForm.is_valid():
        doctor = appointmentForm.cleaned_data['doctorId'].user
        appointment = appointmentForm.save(commit=False)
        appointment.doctorId = doctor.id
        appointment.doctorName = doctor.first_name
        # taken from the login, never from the form, so nobody can book as someone else
        appointment.patientId = request.user.id
        appointment.patientName = request.user.first_name
        appointment.status = False
        appointment.save()
        return redirect('patient-view-appointment')
    return render(
        request,
        'hospital/patient_book_appointment.html',
        {'appointmentForm': appointmentForm, 'patient': request.user.patient},
    )


@login_required(login_url='patientlogin')
@user_passes_test(is_approved_patient, login_url='afterlogin')
def patient_view_doctor_view(request):
    doctors = models.Doctor.objects.select_related('user').filter(status=True)
    # for profile picture of patient in sidebar
    patient = models.Patient.objects.get(user_id=request.user.id)
    return render(request, 'hospital/patient_view_doctor.html', {'patient': patient, 'doctors': doctors})


@login_required(login_url='patientlogin')
@user_passes_test(is_approved_patient, login_url='afterlogin')
def search_doctor_view(request):
    # for profile picture of patient in sidebar
    patient = models.Patient.objects.get(user_id=request.user.id)

    # what was typed in the search box; without it, everyone is listed
    query = request.GET.get('query', '')
    doctors = (
        models.Doctor.objects.all()
        .filter(status=True)
        .filter(Q(department__icontains=query) | Q(user__first_name__icontains=query))
    )
    return render(request, 'hospital/patient_view_doctor.html', {'patient': patient, 'doctors': doctors})


@login_required(login_url='patientlogin')
@user_passes_test(is_approved_patient, login_url='afterlogin')
def patient_view_appointment_view(request):
    # for profile picture of patient in sidebar
    patient = models.Patient.objects.get(user_id=request.user.id)
    appointments = models.Appointment.objects.filter(patientId=request.user.id).order_by(SOONEST)
    return render(request, 'hospital/patient_view_appointment.html', {'appointments': appointments, 'patient': patient})


@login_required(login_url='patientlogin')
@user_passes_test(is_approved_patient, login_url='afterlogin')
def patient_discharge_view(request):
    # for profile picture of patient in sidebar
    patient = models.Patient.objects.get(user_id=request.user.id)
    dischargeDetails = models.PatientDischargeDetails.objects.all().filter(patientId=patient.id).order_by('-id')[:1]
    patientDict = None
    if dischargeDetails:
        patientDict = {
            'is_discharged': True,
            'patient': patient,
            'patientId': patient.id,
            'patientName': patient.get_name,
            'assignedDoctorName': dischargeDetails[0].assignedDoctorName,
            'address': patient.address,
            'mobile': patient.mobile,
            'symptoms': patient.symptoms,
            'admitDate': patient.admitDate,
            'releaseDate': dischargeDetails[0].releaseDate,
            'daySpent': dischargeDetails[0].daySpent,
            'medicineCost': dischargeDetails[0].medicineCost,
            'roomCharge': dischargeDetails[0].roomCharge,
            'doctorFee': dischargeDetails[0].doctorFee,
            'OtherCharge': dischargeDetails[0].OtherCharge,
            'total': dischargeDetails[0].total,
            'currency': dischargeDetails[0].currency,
        }
    else:
        patientDict = {
            'is_discharged': False,
            'patient': patient,
            'patientId': request.user.id,
        }
    return render(request, 'hospital/patient_discharge.html', context=patientDict)


# ------------------------ PATIENT RELATED VIEWS END ------------------------------
# ---------------------------------------------------------------------------------


# ---------------------------------------------------------------------------------
# ------------------------ ABOUT US AND CONTACT US VIEWS START ------------------------------
# ---------------------------------------------------------------------------------
def aboutus_view(request):
    return render(request, 'hospital/aboutus.html')


def contactus_view(request):
    sub = forms.ContactusForm(request.POST or None)
    if request.method == 'POST' and sub.is_valid():
        email = sub.cleaned_data['Email']
        # an email subject must be one line
        name = ' '.join(sub.cleaned_data['Name'].split())
        try:
            EmailMessage(
                f'{name} || {email}', sub.cleaned_data['Message'], to=[settings.CONTACT_EMAIL], reply_to=[email]
            ).send()  # reply_to: answering the email writes to the visitor
        except OSError:  # includes every error smtplib raises
            logger.exception('Contact form: the email could not be sent')
            sub.add_error(None, 'Your message could not be sent. Please try again later.')
        else:
            return render(request, 'hospital/contactussuccess.html')
    return render(request, 'hospital/contactus.html', {'form': sub})


# ---------------------------------------------------------------------------------
# ------------------------ SETTINGS AND ABOUT --------------------------------------
# ---------------------------------------------------------------------------------
def is_owner(user):
    """Whoever runs the server: an account made with `manage.py createsuperuser`.

    Backups hold everyone's data, importing one replaces every account and updating installs code,
    so admins added on the website cannot do these.
    """
    return user.is_active and user.is_superuser


owner_only = user_passes_test(is_owner, login_url='settings')


def settings_view(request):
    context = {
        **account_context(request.user),
        'version': documents.current_version(),
        'is_owner': is_owner(request.user),
    }
    if context['is_owner']:
        context.update(
            import_form=forms.ImportForm(),
            exchange_form=forms.ExchangeForm(),
            currency_form=forms.CurrencyForm(instance=models.SiteSettings.get()),
            self_update=settings.SELF_UPDATE,
            site=models.SiteSettings.get(),
        )
    return render(request, 'hospital/settings.html', context)


def whats_new_view(request):
    return render(
        request, 'hospital/whats_new.html', {**account_context(request.user), 'versions': documents.changelog()}
    )


def privacy_policy_view(request):
    return render(
        request,
        'hospital/document.html',
        {**account_context(request.user), 'html': documents.to_html(documents.read('PRIVACY_POLICY.md'))},
    )


def free_software_view(request):
    return render(
        request, 'hospital/free_software.html', {**account_context(request.user), 'licence': documents.read('LICENSE')}
    )


@require_POST
@owner_only
def download_backup_view(request):
    # small backups stay in memory, larger ones go to a temporary file that deletes itself
    file = tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024)
    backup.create(file)
    file.seek(0)
    response = FileResponse(
        file, as_attachment=True, filename=backup.file_name(), content_type='application/octet-stream'
    )
    response['Cache-Control'] = 'no-store'
    return response


@require_POST
@owner_only
def import_backup_view(request):
    form = forms.ImportForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            copy = backup.restore(form.cleaned_data['file'])
        except backup.BackupError as error:
            messages.error(request, str(error))
        else:
            logout(request)  # the accounts are different now
            messages.success(request, f'Backup imported. Log in again. The replaced data is saved in {copy}')
            return redirect('settings')
    else:
        messages.error(request, 'Choose a .backup file first.')
    return redirect('settings')


@require_POST
@owner_only
def auto_update_view(request):
    site = models.SiteSettings.get()
    site.auto_update = 'auto_update' in request.POST
    site.save(update_fields=['auto_update'])
    messages.success(request, f"Automatic updates are {'on' if site.auto_update else 'off'}.")
    return redirect('settings')


@require_POST
@owner_only
def check_updates_view(request):
    """Look for a new release. Install it if the owner asked to or if automatic updates are on."""
    from . import updates  # here, because some builds leave this file out

    try:
        version = updates.newer_release()
    except updates.UpdateError as error:
        models.SiteSettings.note_update(str(error))
        return redirect('settings')
    if not version:
        models.SiteSettings.note_update('iCare is up to date.')
    elif 'install' in request.POST or models.SiteSettings.get().auto_update:
        models.SiteSettings.note_update(f'Installing {version}. Open this page again in a minute.')
        updates.start_in_background()
    else:
        models.SiteSettings.note_update(f'{version} is available.')
    return redirect('settings')


@login_required(login_url='patientlogin')
def download_my_fhir_view(request):
    return health_file(fhir.write(get_object_or_404(models.Patient, user=request.user)), 'fhir', 'icare-my-record')


def health_file(text, file_format, name):
    """A download that browsers and proxies must not keep a copy of."""
    kind, ending = {'fhir': ('application/fhir+json', 'json'), 'hl7v2': ('application/hl7-v2', 'hl7')}[file_format]
    response = HttpResponse(text, content_type=f'{kind}; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{name}.{ending}"'
    response['Cache-Control'] = 'no-store'
    return response


@require_POST
@owner_only
def export_records_view(request, file_format):
    text = fhir.write() if file_format == 'fhir' else hl7v2.write()
    return health_file(text, file_format, f'icare-records-{date.today()}')


@require_POST
@owner_only
def import_records_view(request):
    form = forms.ExchangeForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, 'Choose an HL7 file first.')
    elif form.cleaned_data['file'].size > 50 * 1024 * 1024:
        messages.error(request, 'This file is too large. The limit is 50 MB.')
    else:
        try:
            added, known = exchange.add(exchange.read(form.cleaned_data['file'].read()))
        except exchange.ExchangeError as error:
            messages.error(request, str(error))
        else:
            messages.success(
                request,
                f'Added {added} records; {known} were already here. Approve the new ones on the approval pages. '
                'Imported people can log in once you set a password for them under Update.',
            )
    return redirect('settings')


@require_POST
@owner_only
def currency_view(request):
    form = forms.CurrencyForm(request.POST, instance=models.SiteSettings.get())
    if form.is_valid():
        form.save()
        messages.success(request, 'The currency is saved. Existing invoices keep theirs.')
    else:
        messages.error(request, 'Choose a currency from the list.')
    return redirect('settings')


def picture_view(request, name):
    """A profile picture, for the people who may see it. For anyone else it does not exist."""
    user = request.user
    # the owner of the picture decides who may see it
    doctor = models.Doctor.objects.filter(profile_pic=name).first()
    patient = None if doctor else models.Patient.objects.filter(profile_pic=name).first()
    if doctor:
        # patients choose their doctor from a list with pictures
        allowed = (
            doctor.user_id == user.id
            or is_admin(user)
            or (doctor.status and (is_approved_patient(user) or is_approved_doctor(user)))
        )
    elif patient:
        allowed = (
            patient.user_id == user.id
            or is_admin(user)
            or (
                is_approved_doctor(user)
                and (
                    patient.assignedDoctorId == user.id
                    or models.Appointment.objects.filter(
                        status=True, doctorId=user.id, patientId=patient.user_id
                    ).exists()
                )
            )
        )
    else:
        allowed = False
    if not allowed or not default_storage.exists(name):
        raise Http404
    response = FileResponse(default_storage.open(name))
    response['Cache-Control'] = 'private, max-age=300'
    return response


# ---------------------------------------------------------------------------------
# ------------------------ ACCOUNT VIEWS, FOR EVERY ROLE ---------------------------
# ---------------------------------------------------------------------------------
def account_context(user):
    """The page layout for this user's role and the profile whose picture it shows."""
    if is_admin(user):
        return {'base_template': 'hospital/admin_base.html'}
    if is_approved_doctor(user):
        return {'base_template': 'hospital/doctor_base.html', 'doctor': user.doctor}
    if is_approved_patient(user):
        return {'base_template': 'hospital/patient_base.html', 'patient': user.patient}
    return {'base_template': 'hospital/homebase.html'}


@login_required(login_url='patientlogin')
def my_account_view(request):
    form = forms.EmailForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your email address is saved.' if request.user.email else 'You get no reminders now.')
        return redirect('my-account')
    return render(
        request,
        'hospital/my_account.html',
        {
            **account_context(request.user),
            'password_changed': 'password-changed' in request.GET,
            'email_form': form,
            'sends_email': bool(settings.EMAIL_HOST_NAME),
            'reminder_hours': settings.REMINDER_HOURS,
            'has_patient_record': models.Patient.objects.filter(user=request.user).exists(),
        },
    )


class ChangePasswordView(PasswordChangeView):
    template_name = 'hospital/change_password.html'

    @method_decorator(login_required(login_url='patientlogin'))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def get_success_url(self):
        return reverse('my-account') + '?password-changed'

    def get_context_data(self, **kwargs):
        return {**super().get_context_data(**kwargs), **account_context(self.request.user)}


# Everything stored about the logged-in person, for them to keep or take elsewhere. Doctors get
# their details only: their appointments are their patients' health data.
@login_required(login_url='patientlogin')
def download_my_data_view(request):
    user = request.user
    data = {
        'account': {
            field: getattr(user, field)
            for field in ('username', 'first_name', 'last_name', 'email', 'date_joined', 'last_login')
        }
    }
    doctor = models.Doctor.objects.filter(user=user).first()
    if doctor:
        data['doctor'] = model_to_dict(doctor, exclude=['id', 'user', 'profile_pic', 'status'])
        data['doctor'].update(approved=doctor.status, profile_picture=doctor.profile_pic.name)
    patient = models.Patient.objects.filter(user=user).first()
    if patient:
        assigned = models.User.objects.filter(id=patient.assignedDoctorId).first()
        data['patient'] = {
            'address': patient.address,
            'mobile': patient.mobile,
            'symptoms': patient.symptoms,
            'assigned_doctor': assigned.get_full_name() if assigned else None,
            'admitted': patient.admitDate,
            'approved': patient.status,
            'profile_picture': patient.profile_pic.name,
        }
        data['appointments'] = [
            {
                'doctor': a.doctorName,
                'time': a.startsAt,
                'booked': a.appointmentDate,
                'description': a.description,
                'approved': a.status,
            }
            for a in models.Appointment.objects.filter(patientId=user.id).order_by('id')
        ]
        invoices = models.PatientDischargeDetails.objects.filter(patientId=patient.id).order_by('id')
        data['invoices'] = [
            {
                name: money.plain(value, i['currency']) if isinstance(value, Decimal) else value
                for name, value in i.items()
            }
            for i in invoices.values()
        ]
    response = JsonResponse(data, json_dumps_params={'indent': 2, 'ensure_ascii': False})
    response['Content-Disposition'] = 'attachment; filename="icare-my-data.json"'
    response['Cache-Control'] = 'no-store'
    return response


# Developed By : ASPTechnologies Incorporation
# GitHub: https://github.com/ASPTechInc
