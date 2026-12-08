from api_fhir_r4.converters.claimConverter import ClaimConverter
from api_fhir_r4.models import ClaimV2 as Claim
from api_fhir_r4.tests import ClaimTestMixin
from api_fhir_r4.tests.mixin import ConvertToImisTestMixin, ConvertToFhirTestMixin, ConvertJsonToFhirTestMixin
from claim.models import ClaimServiceItem, ClaimServiceService
from api_fhir_r4.configurations import GeneralConfiguration
from api_fhir_r4.converters import ReferenceConverterMixin
from api_fhir_r4.configurations import R4ClaimConfig
from unittest.mock import patch, MagicMock
from api_fhir_r4.serializers.claimSerializer import ClaimSerializer


class ClaimConverterTestCase(ClaimTestMixin,
                             ConvertToImisTestMixin,
                             ConvertToFhirTestMixin,
                             ConvertJsonToFhirTestMixin):
    converter = ClaimConverter
    fhir_resource = Claim
    json_repr = 'test/test_claim.json'


    def test_claim_service_sub_items_and_sub_services_round_trip(self):
        ClaimServiceItem.objects.create(
            claim_service=self.test_claim_service,
            item=self.test_claim_item.item,
            qty_displayed=4,
            qty_provided=3,
            price_asked=125.50,
            audit_user_id=self._ADMIN_AUDIT_USER_ID,
        )

        ClaimServiceService.objects.create(
            claim_service=self.test_claim_service,
            service=self.test_claim_service.service,
            qty_displayed=2,
            qty_provided=1,
            price_asked=250.00,
            audit_user_id=self._ADMIN_AUDIT_USER_ID,
        )

        # Act: convert IMIS -> FHIR.
        fhir_claim = ClaimConverter.to_fhir_obj(self.test_claim)

        fhir_service = next(
            item for item in fhir_claim.item
            if item.category.text == R4ClaimConfig.get_fhir_claim_service_code()
        )

        # Assert: the two children are represented in Claim.item.detail.
        self.assertEqual(2, len(fhir_service.detail))

        medication_detail = fhir_service.detail[0]
        service_detail = fhir_service.detail[1]

        self.assertEqual(1, medication_detail.sequence)
        self.assertEqual(self.test_claim_item.item.code,
                        medication_detail.productOrService.text)
        self.assertEqual(3, medication_detail.quantity.value)
        self.assertEqual(125.50, medication_detail.unitPrice.value)

        self.assertEqual(2, service_detail.sequence)
        self.assertEqual(self.test_claim_service.service.code,
                        service_detail.productOrService.text)
        self.assertEqual(1, service_detail.quantity.value)
        self.assertEqual(250.00, service_detail.unitPrice.value)

        # Verify the qty-asked extensions.
        qty_asked_url = ClaimConverter._get_service_child_extension_url(
            'qty-asked'
        )

        medication_qty_asked = ClaimConverter.get_fhir_extension_by_url(
            medication_detail.extension, qty_asked_url
        )
        service_qty_asked = ClaimConverter.get_fhir_extension_by_url(
            service_detail.extension, qty_asked_url
        )

        self.assertEqual(4, medication_qty_asked.valueQuantity.value)
        self.assertEqual(2, service_qty_asked.valueQuantity.value)

        # Act: convert FHIR -> IMIS.
        imis_claim = ClaimConverter.to_imis_obj(
            fhir_claim.dict(),
            self._ADMIN_AUDIT_USER_ID,
        )

        converted_service = imis_claim.submit_services[0]

        # Assert: both child collections have been reconstructed.
        self.assertEqual(1, len(converted_service._fhir_service_item_set))
        self.assertEqual(1, len(converted_service._fhir_service_service_set))

        medication_payload = converted_service._fhir_service_item_set[0]
        service_payload = converted_service._fhir_service_service_set[0]

        self.assertEqual(self.test_claim_item.item.code,
                        medication_payload['sub_item_code'])
        self.assertEqual(4, medication_payload['qty_asked'])
        self.assertEqual(3, medication_payload['qty_provided'])
        self.assertEqual(125.50, medication_payload['price_asked'])

        self.assertEqual(self.test_claim_service.service.code,
                        service_payload['sub_service_code'])
        self.assertEqual(2, service_payload['qty_asked'])
        self.assertEqual(1, service_payload['qty_provided'])
        self.assertEqual(250.00, service_payload['price_asked'])


    def test_create_serializes_service_children_without_mutating_model(self):

        ClaimServiceItem.objects.create(
            claim_service=self.test_claim_service,
            item=self.test_claim_item.item,
            qty_displayed=4,
            qty_provided=3,
            price_asked=125.50,
            audit_user_id=self._ADMIN_AUDIT_USER_ID,
        )

        ClaimServiceService.objects.create(
            claim_service=self.test_claim_service,
            service=self.test_claim_service.service,
            qty_displayed=2,
            qty_provided=1,
            price_asked=250.00,
            audit_user_id=self._ADMIN_AUDIT_USER_ID,
        )

        fhir_claim = ClaimConverter.to_fhir_obj(self.test_claim)
        imis_claim = ClaimConverter.to_imis_obj(
            fhir_claim.dict(),
            self._ADMIN_AUDIT_USER_ID,
        )

        claim_service = imis_claim.submit_services[0]

        original_service_attributes = dict(claim_service.__dict__)
        original_item_attributes = dict(imis_claim.submit_items[0].__dict__)

        request = MagicMock()
        request.user.has_perms.return_value = True

        serializer = ClaimSerializer(context={'request': request})

        validated_data = {
            'date_claimed': imis_claim.date_claimed,
            'date_from': imis_claim.date_from,
            'date_to': imis_claim.date_to,
            'code': imis_claim.code,
            'claimed': imis_claim.claimed,
            'explanation': imis_claim.explanation,
            'adjustment': getattr(imis_claim, 'adjustment', None),
            'category': getattr(imis_claim, 'category', None),
            'visit_type': imis_claim.visit_type,
            'guarantee_id': imis_claim.guarantee_id,
            'insuree_id': self.test_insuree.id,
            'health_facility_id': self.test_hf.id,
            'admin_id': self.test_claim_admin.id,
            'health_facility_code': self.test_hf.code,
            'insuree_chf_id': self.test_insuree.chf_id,
            'claim_admin_code': self.test_claim_admin.code,
            'submit_items': imis_claim.submit_items,
            'submit_services': imis_claim.submit_services,
            'claim_attachments': [],
        }

        contained = {
            'items__Medication': [],
            'services__ActivityDefinition': [],
        }

        # Act: use the real serializer create() and submission preparation.
        with patch.object(
            serializer,
            '_create_or_update_contained',
            return_value=contained,
        ), patch.object(
            serializer,
            'create_claim_response',
            return_value=None,
        ), patch.object(
            serializer,
            'create_claim_attachments',
        ), patch(
            'api_fhir_r4.serializers.claimSerializer.ClaimSubmitService'
        ) as mock_submit_service, patch(
            'api_fhir_r4.serializers.claimSerializer.GeneralConfiguration.'
            'get_claim_rule_engine_validation',
            return_value=False,
        ):

            serializer.create(validated_data)

        # Assert: the real submission service receives the reconstructed payload.
        submitted_data = mock_submit_service.return_value.enter_and_submit.call_args.args[0]

        self.assertEqual(1, len(submitted_data['services']))

        service_payload = submitted_data['services'][0]

        self.assertEqual(1, len(service_payload['service_item_set']))
        self.assertEqual(1, len(service_payload['service_service_set']))

        self.assertEqual(
            4,
            service_payload['service_item_set'][0]['qty_asked'],
        )
        self.assertEqual(
            3,
            service_payload['service_item_set'][0]['qty_provided'],
        )
        self.assertEqual(
            125.50,
            service_payload['service_item_set'][0]['price_asked'],
        )

        self.assertEqual(
            2,
            service_payload['service_service_set'][0]['qty_asked'],
        )
        self.assertEqual(
            1,
            service_payload['service_service_set'][0]['qty_provided'],
        )
        self.assertEqual(
            250.00,
            service_payload['service_service_set'][0]['price_asked'],
        )

        # The serializer must not mutate the original Django model instances.
        self.assertEqual(
            original_service_attributes,
            claim_service.__dict__,
        )
        self.assertEqual(
            original_item_attributes,
            imis_claim.submit_items[0].__dict__,
        )


    def test_fhir_object_reference_fields_includes_service_child_references(self):
        fhir_claim = ClaimConverter.to_fhir_obj(self.test_claim)

        serializer = ClaimSerializer()

        # Add a child reference to the existing service detail.
        reference_url = ClaimConverter._get_service_child_extension_url(
            'reference'
        )

        child_reference = ClaimConverter.build_fhir_resource_reference(
            self.test_claim_item.item,
            type='Medication',
            reference_type=ReferenceConverterMixin.UUID_REFERENCE_TYPE,
        )

        service_item = next(
            item for item in fhir_claim.item
            if item.category.text == R4ClaimConfig.get_fhir_claim_service_code()
        )

        detail = service_item.detail[0]
        detail.extension.append(
            ClaimConverter.build_fhir_reference_extension(
                child_reference,
                reference_url,
            )
        )

        # Act
        references = serializer.fhir_object_reference_fields(fhir_claim)

        # Assert
        reference_values = [
            reference.reference for reference in references
        ]

        self.assertIn(child_reference.reference, reference_values)
        self.assertIn(fhir_claim.patient.reference, reference_values)
        self.assertIn(fhir_claim.provider.reference, reference_values)
        self.assertIn(fhir_claim.enterer.reference, reference_values)
