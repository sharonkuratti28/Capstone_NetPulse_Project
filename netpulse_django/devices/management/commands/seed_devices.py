from django.core.management.base import BaseCommand

from devices.models import Device


SEED_DEVICES = [
    ('NP-DEMO-RTR-001', 'Chennai Edge Router', Device.DeviceType.ROUTER, '10.80.1.1', Device.Status.ONLINE, 'Chennai'),
    ('NP-DEMO-RTR-002', 'Bengaluru Core Router', Device.DeviceType.ROUTER, '10.80.2.1', Device.Status.ONLINE, 'Bengaluru'),
    ('NP-DEMO-RTR-003', 'Hyderabad Branch Router', Device.DeviceType.ROUTER, '10.80.3.1', Device.Status.ONLINE, 'Hyderabad'),
    ('NP-DEMO-RTR-004', 'Coimbatore Edge Router', Device.DeviceType.ROUTER, '10.80.4.1', Device.Status.ONLINE, 'Coimbatore'),
    ('NP-DEMO-RTR-005', 'Mumbai Transit Router', Device.DeviceType.ROUTER, '10.80.5.1', Device.Status.OFFLINE, 'Mumbai'),
    ('NP-DEMO-SW-001', 'Chennai Access Switch', Device.DeviceType.SWITCH, '10.80.1.2', Device.Status.ONLINE, 'Chennai'),
    ('NP-DEMO-SW-002', 'Bengaluru Distribution Switch', Device.DeviceType.SWITCH, '10.80.2.2', Device.Status.ONLINE, 'Bengaluru'),
    ('NP-DEMO-SW-003', 'Hyderabad Floor Switch', Device.DeviceType.SWITCH, '10.80.3.2', Device.Status.ONLINE, 'Hyderabad'),
    ('NP-DEMO-SW-004', 'Coimbatore Access Switch', Device.DeviceType.SWITCH, '10.80.4.2', Device.Status.OFFLINE, 'Coimbatore'),
    ('NP-DEMO-SW-005', 'Mumbai Core Switch', Device.DeviceType.SWITCH, '10.80.5.2', Device.Status.ONLINE, 'Mumbai'),
    ('NP-DEMO-SRV-001', 'Chennai Identity Server', Device.DeviceType.SERVER, '10.80.1.10', Device.Status.ONLINE, 'Chennai'),
    ('NP-DEMO-SRV-002', 'Bengaluru File Server', Device.DeviceType.SERVER, '10.80.2.10', Device.Status.ONLINE, 'Bengaluru'),
    ('NP-DEMO-SRV-003', 'Hyderabad App Server', Device.DeviceType.SERVER, '10.80.3.10', Device.Status.OFFLINE, 'Hyderabad'),
    ('NP-DEMO-SRV-004', 'Coimbatore Backup Server', Device.DeviceType.SERVER, '10.80.4.10', Device.Status.ONLINE, 'Coimbatore'),
    ('NP-DEMO-SRV-005', 'Mumbai Metrics Server', Device.DeviceType.SERVER, '10.80.5.10', Device.Status.OFFLINE, 'Mumbai'),
]


class Command(BaseCommand):
    help = 'Create the NetPulse demo devices without changing existing records.'

    def handle(self, *args, **options):
        created_count = 0
        existing_count = 0
        for device_id, name, device_type, ip_address, status, location in SEED_DEVICES:
            _, created = Device.objects.get_or_create(
                device_id=device_id,
                defaults={
                    'device_name': name,
                    'device_type': device_type,
                    'ip_address': ip_address,
                    'status': status,
                    'location': location,
                },
            )
            if created:
                created_count += 1
            else:
                existing_count += 1

        self.stdout.write(self.style.SUCCESS(
            f'Created: {created_count}; already existed: {existing_count}; '
            f'current total: {Device.objects.count()}'
        ))