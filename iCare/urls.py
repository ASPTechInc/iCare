"""

Developed By : ASPTechnologies Incorporation
GitHub: https://github.com/ASPTechInc

"""

from django.conf import settings
from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path, re_path

from hospital import views

# Which view answers each address. Views check for themselves who may open them.
# -------------PUBLIC, ACCOUNT AND ADMIN URLS
urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home_view, name=''),
    path('aboutus', views.aboutus_view),
    path('contactus', views.contactus_view),
    path('settings', views.settings_view, name='settings'),
    path('settings/backup', views.download_backup_view, name='download-backup'),
    path('settings/import', views.import_backup_view, name='import-backup'),
    path('settings/currency', views.currency_view, name='currency'),
    path('settings/records/import', views.import_records_view, name='import-records'),
    re_path('^settings/records/(fhir|hl7v2)$', views.export_records_view, name='export-records'),
    path('my-account/fhir', views.download_my_fhir_view, name='download-my-fhir'),
    path('whats-new', views.whats_new_view, name='whats-new'),
    path('privacy-policy', views.privacy_policy_view, name='privacy-policy'),
    path('media/<path:name>', views.picture_view, name='picture'),
    path('free-software', views.free_software_view, name='free-software'),
    path('my-account', views.my_account_view, name='my-account'),
    path('my-account/data', views.download_my_data_view, name='download-my-data'),
    path('my-account/password', views.ChangePasswordView.as_view(), name='change-password'),
    path('adminclick', views.adminclick_view),
    path('doctorclick', views.doctorclick_view),
    path('patientclick', views.patientclick_view),
    path('adminsignup', views.admin_signup_view, name='adminsignup'),
    path('doctorsignup', views.doctor_signup_view, name='doctorsignup'),
    path('patientsignup', views.patient_signup_view),
    path('adminlogin', LoginView.as_view(template_name='hospital/adminlogin.html'), name='adminlogin'),
    path('doctorlogin', LoginView.as_view(template_name='hospital/doctorlogin.html'), name='doctorlogin'),
    path('patientlogin', LoginView.as_view(template_name='hospital/patientlogin.html'), name='patientlogin'),
    path('afterlogin', views.afterlogin_view, name='afterlogin'),
    path('logout', LogoutView.as_view(template_name='hospital/index.html'), name='logout'),
    path('admin-dashboard', views.admin_dashboard_view, name='admin-dashboard'),
    path('admin-doctor', views.admin_doctor_view, name='admin-doctor'),
    path('admin-view-doctor', views.admin_view_doctor_view, name='admin-view-doctor'),
    path(
        'delete-doctor-from-hospital/<int:pk>',
        views.delete_doctor_from_hospital_view,
        name='delete-doctor-from-hospital',
    ),
    path('update-doctor/<int:pk>', views.update_doctor_view, name='update-doctor'),
    path('admin-add-doctor', views.admin_add_doctor_view, name='admin-add-doctor'),
    path('admin-approve-doctor', views.admin_approve_doctor_view, name='admin-approve-doctor'),
    path('approve-doctor/<int:pk>', views.approve_doctor_view, name='approve-doctor'),
    path('reject-doctor/<int:pk>', views.reject_doctor_view, name='reject-doctor'),
    path(
        'admin-view-doctor-specialisation',
        views.admin_view_doctor_specialisation_view,
        name='admin-view-doctor-specialisation',
    ),
    path('admin-patient', views.admin_patient_view, name='admin-patient'),
    path('admin-view-patient', views.admin_view_patient_view, name='admin-view-patient'),
    path(
        'delete-patient-from-hospital/<int:pk>',
        views.delete_patient_from_hospital_view,
        name='delete-patient-from-hospital',
    ),
    path('update-patient/<int:pk>', views.update_patient_view, name='update-patient'),
    path('admin-add-patient', views.admin_add_patient_view, name='admin-add-patient'),
    path('admin-approve-patient', views.admin_approve_patient_view, name='admin-approve-patient'),
    path('approve-patient/<int:pk>', views.approve_patient_view, name='approve-patient'),
    path('reject-patient/<int:pk>', views.reject_patient_view, name='reject-patient'),
    path('admin-discharge-patient', views.admin_discharge_patient_view, name='admin-discharge-patient'),
    path('discharge-patient/<int:pk>', views.discharge_patient_view, name='discharge-patient'),
    path('download-pdf/<int:pk>', views.download_pdf_view, name='download-pdf'),
    path('admin-appointment', views.admin_appointment_view, name='admin-appointment'),
    path('admin-view-appointment', views.admin_view_appointment_view, name='admin-view-appointment'),
    path('admin-add-appointment', views.admin_add_appointment_view, name='admin-add-appointment'),
    path('admin-approve-appointment', views.admin_approve_appointment_view, name='admin-approve-appointment'),
    path('approve-appointment/<int:pk>', views.approve_appointment_view, name='approve-appointment'),
    path('reject-appointment/<int:pk>', views.reject_appointment_view, name='reject-appointment'),
    path('update-appointment/<int:pk>', views.update_appointment_view, name='update-appointment'),
    path('appointment/<int:pk>.ics', views.appointment_calendar_view, name='appointment-calendar'),
]

# Builds without self-updating do not have these addresses at all
if settings.SELF_UPDATE:
    urlpatterns += [
        path('settings/auto-update', views.auto_update_view, name='auto-update'),
        path('settings/check-updates', views.check_updates_view, name='check-updates'),
    ]


# ---------FOR DOCTOR RELATED URLS-------------------------------------
urlpatterns += [
    path('doctor-dashboard', views.doctor_dashboard_view, name='doctor-dashboard'),
    path('search', views.search_view, name='search'),
    path('doctor-patient', views.doctor_patient_view, name='doctor-patient'),
    path('doctor-view-patient', views.doctor_view_patient_view, name='doctor-view-patient'),
    path(
        'doctor-view-discharge-patient', views.doctor_view_discharge_patient_view, name='doctor-view-discharge-patient'
    ),
    path('doctor-appointment', views.doctor_appointment_view, name='doctor-appointment'),
    path('doctor-view-appointment', views.doctor_view_appointment_view, name='doctor-view-appointment'),
    path('doctor-delete-appointment', views.doctor_delete_appointment_view, name='doctor-delete-appointment'),
    path('delete-appointment/<int:pk>', views.delete_appointment_view, name='delete-appointment'),
]


# ---------FOR PATIENT RELATED URLS-------------------------------------
urlpatterns += [
    path('patient-dashboard', views.patient_dashboard_view, name='patient-dashboard'),
    path('patient-appointment', views.patient_appointment_view, name='patient-appointment'),
    path('patient-book-appointment', views.patient_book_appointment_view, name='patient-book-appointment'),
    path('patient-view-appointment', views.patient_view_appointment_view, name='patient-view-appointment'),
    path('patient-view-doctor', views.patient_view_doctor_view, name='patient-view-doctor'),
    path('searchdoctor', views.search_doctor_view, name='searchdoctor'),
    path('patient-discharge', views.patient_discharge_view, name='patient-discharge'),
]

# Developed By : ASPTechnologies Incorporation
# GitHub: https://github.com/ASPTechInc
