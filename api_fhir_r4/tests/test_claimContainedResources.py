
from unittest import TestCase
from unittest.mock import MagicMock, patch

from api_fhir_r4.containedResources import claimContainedResources as contained


class ClaimContainedResourcesTestCase(TestCase):

    def test_unique_resources_removes_none_and_duplicates(self):
        resource1 = MagicMock(uuid='uuid-1', id=1)
        resource2 = MagicMock(uuid='uuid-2', id=2)

        result = contained._unique_resources([
            resource1,
            None,
            resource2,
            resource1,
        ])

        self.assertEqual(2, len(result))
        self.assertIn(resource1, result)
        self.assertIn(resource2, result)

    def test_unique_resources_uses_id_when_uuid_is_missing(self):
        resource1 = MagicMock(uuid=None, id=10)
        resource2 = MagicMock(uuid=None, id=10)

        result = contained._unique_resources([
            resource1,
            resource2,
        ])

        self.assertEqual(1, len(result))

    @patch(
        'api_fhir_r4.containedResources.claimContainedResources.'
        '_current_relations'
    )
    def test_claim_medications_includes_direct_and_service_items(
        self,
        mock_current_relations,
    ):
        direct_item = MagicMock()
        direct_item.item = MagicMock(uuid='med-1', id=1)

        service_child = MagicMock()
        service_child.item = MagicMock(uuid='med-2', id=2)

        claim_service = MagicMock()
        claim_service.items.filter.return_value = [service_child]

        mock_current_relations.side_effect = [
            [direct_item],
            [claim_service],
        ]

        result = contained._claim_medications(
            MagicMock(),
            'items',
        )

        self.assertEqual(2, len(result))
        self.assertIn(direct_item.item, result)
        self.assertIn(service_child.item, result)

        claim_service.items.filter.assert_called_once_with(
            validity_to__isnull=True
        )

    @patch(
        'api_fhir_r4.containedResources.claimContainedResources.'
        '_current_relations'
    )
    def test_claim_activity_definitions_includes_direct_and_child_services(
        self,
        mock_current_relations,
    ):
        direct_service = MagicMock()
        direct_service.service = MagicMock(uuid='service-1', id=1)

        service_child = MagicMock()
        service_child.service = MagicMock(uuid='service-2', id=2)

        claim_service = MagicMock()
        claim_service.services.filter.return_value = [service_child]

        mock_current_relations.side_effect = [
            [direct_service],
            [claim_service],
        ]

        result = contained._claim_activity_definitions(
            MagicMock(),
            'services',
        )

        self.assertEqual(2, len(result))
        self.assertIn(direct_service.service, result)
        self.assertIn(service_child.service, result)

        claim_service.services.filter.assert_called_once_with(
            validity_to__isnull=True
        )
