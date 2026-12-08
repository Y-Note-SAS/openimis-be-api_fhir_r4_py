from typing import Dict, Type

from api_fhir_r4.containedResources.containedResources import AbstractContainedResourceCollection, \
    ContainedResourceDefinition
from api_fhir_r4.serializers import BaseFHIRSerializer, PatientSerializer, GroupSerializer, \
    HealthFacilityOrganisationSerializer, ClaimAdminPractitionerSerializer, MedicationSerializer, \
    ActivityDefinitionSerializer, ClaimAdminPractitionerRoleSerializer

def _current_relations(model, field):
    return model.__getattribute__(field).filter(validity_to=None).all()

def _unique_resources(resources):
    unique = {}
    for resource in resources:
        if resource is not None:
            key = getattr(resource, 'uuid', None) or getattr(resource, 'id', id(resource))
            unique[key] = resource
    return list(unique.values())

def _claim_medications(model, field):
    resources = [claim_item.item for claim_item in _current_relations(model, field)]
    for claim_service in _current_relations(model, 'services'):
        resources.extend(child.item for child in claim_service.items.filter(validity_to__isnull=True))
    return _unique_resources(resources)

def _claim_activity_definitions(model, field):
    resources = [claim_service.service for claim_service in _current_relations(model, field)]
    for claim_service in _current_relations(model, 'services'):
        resources.extend(child.service for child in claim_service.services.filter(validity_to__isnull=True))

    return _unique_resources(resources)

class ClaimContainedResources(AbstractContainedResourceCollection):
    @classmethod
    def _definitions_for_serializers(cls) -> Dict[Type[BaseFHIRSerializer], ContainedResourceDefinition]:
        return {
            PatientSerializer: ContainedResourceDefinition('insuree', 'Patient'),
            GroupSerializer: ContainedResourceDefinition(
                'insuree', 'Group',
                lambda model, field: model.__getattribute__(field).family
            ),
            HealthFacilityOrganisationSerializer: ContainedResourceDefinition('health_facility', 'Organization'),
            ClaimAdminPractitionerSerializer: ContainedResourceDefinition('admin', 'Practitioner'),
            ClaimAdminPractitionerRoleSerializer: ContainedResourceDefinition('admin', 'PractitionerRole'),
            MedicationSerializer: ContainedResourceDefinition(
                'items', 'Medication', _claim_medications
            ),
            ActivityDefinitionSerializer: ContainedResourceDefinition(
                'services', 'ActivityDefinition', _claim_activity_definitions
            ),
        }
