# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""HL7 FHIR R4 (https://hl7.org/fhir/R4/), as a JSON bundle of resources."""

import json
import uuid

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import exchange, money
from .models import APPOINTMENT_LENGTH, Appointment, Doctor, Patient, PatientDischargeDetails, SiteSettings


def filled(value):
    """FHIR does not allow empty values, so leave them out."""
    if isinstance(value, dict):
        value = {name: filled(item) for name, item in value.items()}
        return {name: item for name, item in value.items() if item not in ('', None, [], {})}
    if isinstance(value, list):
        return [item for item in map(filled, value) if item not in ('', None, [], {})]
    return value


def bundle(patient=None):
    """Everything about one patient or about everyone."""
    site = SiteSettings.get()
    entries = []

    # Made from this website's own identity, so a record has the same address in every export
    def address(kind, number):
        return f'urn:uuid:{uuid.uuid5(site.site_id, f"{kind}/{number}")}'

    def reference(kind, number, text=''):
        return {'reference': address(kind, number), 'display': text}

    def add(kind, number, **resource):
        full = address(kind, number)
        resource = {'resourceType': kind, 'id': full.removeprefix('urn:uuid:'), **resource}
        entries.append({'fullUrl': full, 'resource': filled(resource)})

    def identifier(item):
        system, _, value = exchange.key_of(item).partition('|')
        return [{'system': system, 'value': value}]

    def person(item):
        user = item.user
        return {
            'name': [{'text': user.get_full_name(), 'family': user.last_name, 'given': [user.first_name]}],
            'telecom': [
                {'system': 'phone', 'value': item.mobile, 'use': 'mobile'} if item.mobile else {},
                {'system': 'email', 'value': user.email} if user.email else {},
            ],
            'address': [{'text': item.address}],
        }

    patients = Patient.objects.select_related('user')
    appointments = Appointment.objects.order_by('pk')
    doctors = Doctor.objects.select_related('user')
    if patient:
        patients = patients.filter(pk=patient.pk)
        appointments = appointments.filter(patientId=patient.user_id)
        involved = {patient.assignedDoctorId, *appointments.values_list('doctorId', flat=True)}
        doctors = doctors.filter(user_id__in=involved)
    patients, doctors = list(patients.order_by('pk')), {d.user_id: d for d in doctors.order_by('pk')}
    patient_of_user = {p.user_id: p for p in patients}

    for doctor in doctors.values():
        add('Practitioner', doctor.pk, identifier=identifier(doctor), active=doctor.status, **person(doctor))
        add(
            'PractitionerRole',
            doctor.pk,
            practitioner=reference('Practitioner', doctor.pk),
            specialty=[{'text': doctor.department}],
        )
    for item in patients:
        doctor = doctors.get(item.assignedDoctorId)
        add(
            'Patient',
            item.pk,
            identifier=identifier(item),
            active=item.status,
            **person(item),
            generalPractitioner=[reference('Practitioner', doctor.pk, doctor.get_name)] if doctor else [],
        )
        add(
            'Condition',
            item.pk,
            clinicalStatus={
                'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/condition-clinical', 'code': 'active'}]
            },
            code={'text': item.symptoms},
            subject=reference('Patient', item.pk),
        )
    for item in appointments:
        who, doctor = patient_of_user.get(item.patientId), doctors.get(item.doctorId)
        if not who or not doctor:
            continue
        # without a time, FHIR allows only a proposal
        status = ('booked' if item.status else 'pending') if item.startsAt else 'proposed'
        # the answer of each participant, which FHIR requires
        answer = 'accepted' if item.status else 'needs-action'
        start = timezone.localtime(item.startsAt) if item.startsAt else None
        add(
            'Appointment',
            item.pk,
            identifier=identifier(item),
            status=status,
            description=item.description,
            start=start.isoformat(timespec='seconds') if start else None,
            end=(start + APPOINTMENT_LENGTH).isoformat(timespec='seconds') if start else None,
            participant=[
                {'actor': reference('Patient', who.pk, who.get_name), 'status': answer},
                {'actor': reference('Practitioner', doctor.pk, doctor.get_name), 'status': answer},
            ],
        )
    numbers = [item.pk for item in patients]
    for item in PatientDischargeDetails.objects.filter(patientId__in=numbers).order_by('pk'):
        charges = {
            'Room': item.roomCharge,
            "Doctor's fee": item.doctorFee,
            'Medicine': item.medicineCost,
            'Other': item.OtherCharge,
        }
        subject = reference('Patient', item.patientId, item.patientName)
        add(
            'Encounter',
            item.pk,
            status='finished',
            **{'class': {'system': 'http://terminology.hl7.org/CodeSystem/v3-ActCode', 'code': 'IMP'}},
            subject=subject,
            period={'start': item.admitDate.isoformat(), 'end': item.releaseDate.isoformat()},
        )
        add(
            'Invoice',
            item.pk,
            status='issued',
            subject=subject,
            date=item.releaseDate.isoformat(),
            lineItem=[
                {
                    'chargeItemCodeableConcept': {'text': name},
                    'priceComponent': [{'type': 'base', 'amount': amount_of(amount, item.currency)}],
                }
                for name, amount in charges.items()
            ],
            totalGross=amount_of(item.total, item.currency),
        )
    return {
        'resourceType': 'Bundle',
        'type': 'collection',
        'timestamp': timezone.localtime().isoformat(timespec='seconds'),
        'entry': entries,
    }


def amount_of(amount, currency):
    return {'value': float(money.plain(amount, currency)), 'currency': currency}


def write(patient=None):
    return json.dumps(bundle(patient), indent=2, ensure_ascii=False)


def read(text):
    data = json.loads(text)
    # a file may also hold a single resource, without a bundle around it
    entries = data.get('entry', []) if data['resourceType'] == 'Bundle' else [{'resource': data}]
    resources, keys = [], {}
    for entry in entries:
        resource = entry.get('resource')
        if not resource:
            continue
        kind, number = resource['resourceType'], resource.get('id', '')
        first = (resource.get('identifier') or [{}])[0]
        full = entry.get('fullUrl') or f'{kind}/{number}'
        key = f'{first["system"]}|{first["value"]}' if first.get('system') and first.get('value') else f'fhir|{full}'
        resources.append((kind, key, resource))
        # other resources may point to it in either way
        keys[full] = key
        if number:
            keys[f'{kind}/{number}'] = key

    def target(reference):
        return keys.get((reference or {}).get('reference', ''), '')

    def person(key, resource, **more):
        name = (resource.get('name') or [{}])[0]
        first, last = ' '.join(name.get('given') or []), name.get('family', '')
        if not first and not last:
            first, _, last = name.get('text', '').partition(' ')
        phone = next((t.get('value', '') for t in resource.get('telecom') or [] if t.get('system') == 'phone'), '')
        place = (resource.get('address') or [{}])[0]
        written = [*(place.get('line') or []), place.get('city'), place.get('postalCode'), place.get('country')]
        address = place.get('text') or ', '.join(filter(None, written))
        return exchange.Person(key, first, last, address, phone, **more)

    # FHIR keeps a doctor's department and a patient's symptoms in separate resources
    departments, symptoms = {}, {}
    for kind, _, resource in resources:
        if kind == 'PractitionerRole':
            departments[target(resource.get('practitioner'))] = words((resource.get('specialty') or [{}])[0])
        elif kind == 'Condition':
            symptoms.setdefault(target(resource['subject']), []).append(words(resource.get('code') or {}))

    people = {kind: {key for other, key, _ in resources if other == kind} for kind in ('Patient', 'Practitioner')}
    records = exchange.Records()
    for kind, key, resource in resources:
        if kind == 'Practitioner':
            records.doctors.append(person(key, resource, department=departments.get(key, '')))
        elif kind == 'Patient':
            doctor = target((resource.get('generalPractitioner') or [{}])[0])
            text = ', '.join(filter(None, symptoms.get(key, [])))
            records.patients.append(person(key, resource, symptoms=text, doctor=doctor))
        elif kind == 'Appointment' and resource.get('status') not in ('cancelled', 'noshow', 'entered-in-error'):
            actors = [(p.get('actor') or {}) for p in resource['participant']]
            named = [target(actor) for actor in actors]
            starts = parse_datetime(resource['start']) if resource.get('start') else None
            if starts and timezone.is_naive(starts):
                raise ValueError('FHIR times need a time zone')
            records.bookings.append(
                exchange.Booking(
                    key,
                    patient=next((k for k in named if k in people['Patient']), ''),
                    doctor=next((k for k in named if k in people['Practitioner']), ''),
                    description=resource.get('description', ''),
                    starts=starts,
                )
            )
    return records


def words(concept):
    """The readable text of a coded concept."""
    coding = (concept.get('coding') or [{}])[0]
    return concept.get('text') or coding.get('display') or coding.get('code') or ''
