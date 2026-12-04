from io import StringIO

from django.contrib import admin
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import Device


class DeviceFactoryMixin:
	def make_device(self, **overrides):
		fields = {
			'device_id': 'NP-TEST-001',
			'device_name': 'Test Edge Router',
			'device_type': Device.DeviceType.ROUTER,
			'ip_address': '10.20.0.1',
			'location': 'Chennai',
		}
		fields.update(overrides)
		return Device.objects.create(**fields)


class DeviceModelTests(DeviceFactoryMixin, TestCase):
	def test_status_defaults_to_online(self):
		device = self.make_device()
		self.assertEqual(device.status, Device.Status.ONLINE)

	def test_device_id_is_unique(self):
		self.make_device()
		with self.assertRaises(IntegrityError):
			with transaction.atomic():
				self.make_device(device_name='Duplicate ID')

	def test_string_representation(self):
		device = self.make_device()
		self.assertEqual(str(device), 'NP-TEST-001 - Test Edge Router')

	def test_device_is_registered_with_expected_admin_controls(self):
		model_admin = admin.site._registry[Device]
		self.assertEqual(model_admin.list_display, ('device_id', 'device_name', 'device_type', 'ip_address', 'status', 'location'))
		self.assertEqual(model_admin.search_fields, ('device_id', 'device_name', 'ip_address'))
		self.assertEqual(model_admin.list_filter, ('device_type', 'status'))


class DashboardTests(DeviceFactoryMixin, TestCase):
	def setUp(self):
		self.make_device(device_id='NP-TEST-001', location='Chennai')
		self.make_device(device_id='NP-TEST-002', device_name='Bengaluru Core Switch', device_type=Device.DeviceType.SWITCH, ip_address='10.20.0.2', status=Device.Status.OFFLINE, location='Bengaluru')
		self.make_device(device_id='NP-TEST-003', device_name='Hyderabad App Server', device_type=Device.DeviceType.SERVER, ip_address='10.20.0.3', location='Hyderabad')

	def test_dashboard_uses_database_totals(self):
		response = self.client.get(reverse('devices:dashboard'))
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.context['stats'], {'total': 3, 'online': 2, 'offline': 1})
		self.assertEqual(response.context['location_count'], 3)

	def test_inventory_lists_all_requested_fields(self):
		response = self.client.get(reverse('devices:device_list'))
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.context['result_count'], 3)
		self.assertContains(response, 'NP-TEST-001')
		self.assertContains(response, '10.20.0.1')
		self.assertContains(response, 'Chennai')

	def test_search_matches_name_id_ip_or_location(self):
		for query in ('Bengaluru Core', 'NP-TEST-002', '10.20.0.2', 'Bengaluru'):
			with self.subTest(query=query):
				response = self.client.get(reverse('devices:device_list'), {'q': query})
				self.assertEqual(response.context['result_count'], 1)
				self.assertContains(response, 'NP-TEST-002')

	def test_type_and_status_filters_can_be_combined(self):
		response = self.client.get(reverse('devices:device_list'), {
			'device_type': Device.DeviceType.SWITCH,
			'status': Device.Status.OFFLINE,
		})
		self.assertEqual(response.context['result_count'], 1)
		self.assertContains(response, 'Bengaluru Core Switch')

	def test_invalid_filter_values_are_ignored(self):
		response = self.client.get(reverse('devices:device_list'), {'device_type': 'unknown', 'status': 'unknown'})
		self.assertEqual(response.context['result_count'], 3)


class EmptyDashboardTests(TestCase):
	def test_dashboard_and_inventory_show_empty_states(self):
		dashboard_response = self.client.get(reverse('devices:dashboard'))
		inventory_response = self.client.get(reverse('devices:device_list'))
		self.assertEqual(dashboard_response.context['stats'], {'total': 0, 'online': 0, 'offline': 0})
		self.assertEqual(dashboard_response.context['location_count'], 0)
		self.assertContains(dashboard_response, 'No devices yet')
		self.assertContains(inventory_response, 'No matching devices')


class SeedDevicesTests(DeviceFactoryMixin, TestCase):
	def test_seed_command_is_idempotent_and_reports_expected_counts(self):
		first_output = StringIO()
		second_output = StringIO()
		call_command('seed_devices', stdout=first_output)
		call_command('seed_devices', stdout=second_output)

		self.assertIn('Created: 15; already existed: 0; current total: 15', first_output.getvalue())
		self.assertIn('Created: 0; already existed: 15; current total: 15', second_output.getvalue())
		self.assertEqual(Device.objects.count(), 15)
		self.assertEqual(Device.objects.filter(status=Device.Status.ONLINE).count(), 11)
		self.assertEqual(Device.objects.filter(status=Device.Status.OFFLINE).count(), 4)
		self.assertEqual(Device.objects.values('location').distinct().count(), 5)
		self.assertEqual(Device.objects.filter(device_type=Device.DeviceType.ROUTER).count(), 5)
		self.assertEqual(Device.objects.filter(device_type=Device.DeviceType.SWITCH).count(), 5)
		self.assertEqual(Device.objects.filter(device_type=Device.DeviceType.SERVER).count(), 5)
		self.assertEqual(Device.objects.filter(location='Chennai').count(), 3)
		self.assertEqual(Device.objects.filter(device_name__icontains='server').count(), 5)

	def test_seed_preserves_unrelated_learner_records(self):
		learner_device = self.make_device(device_id='LEARNER-CUSTOM-01', device_name='Learner Lab Router')
		call_command('seed_devices', stdout=StringIO())

		learner_device.refresh_from_db()
		self.assertEqual(Device.objects.count(), 16)
		self.assertEqual(learner_device.device_name, 'Learner Lab Router')
		self.assertEqual(learner_device.location, 'Chennai')

	def test_seed_does_not_overwrite_existing_matching_device_id(self):
		existing_device = self.make_device(
			device_id='NP-DEMO-RTR-001',
			device_name='Learner custom router',
			ip_address='10.99.0.1',
			location='Training lab',
		)
		output = StringIO()
		call_command('seed_devices', stdout=output)

		existing_device.refresh_from_db()
		self.assertEqual(existing_device.device_name, 'Learner custom router')
		self.assertEqual(existing_device.ip_address, '10.99.0.1')
		self.assertEqual(existing_device.location, 'Training lab')
		self.assertIn('Created: 14; already existed: 1; current total: 15', output.getvalue())
from django.test import TestCase

# Create your tests here.
