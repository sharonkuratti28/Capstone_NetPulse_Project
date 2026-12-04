from django.db.models import Count, Q
from django.shortcuts import render

from .models import Device


def get_filtered_devices(params):
	devices = Device.objects.all()
	search = params.get('q', '').strip()
	device_type = params.get('device_type', '')
	status = params.get('status', '')

	if search:
		devices = devices.filter(
			Q(device_name__icontains=search)
			| Q(device_id__icontains=search)
			| Q(ip_address__icontains=search)
			| Q(location__icontains=search)
		)
	if device_type in Device.DeviceType.values:
		devices = devices.filter(device_type=device_type)
	if status in Device.Status.values:
		devices = devices.filter(status=status)

	return devices, search, device_type, status


def dashboard(request):
	location_count = Device.objects.values('location').distinct().count()
	stats = Device.objects.aggregate(
		total=Count('id'),
		online=Count('id', filter=Q(status=Device.Status.ONLINE)),
		offline=Count('id', filter=Q(status=Device.Status.OFFLINE)),
	)
	devices = Device.objects.all()[:6]
	return render(request, 'devices/dashboard.html', {
		'stats': stats,
		'device_total': stats['total'],
		'location_count': location_count,
		'devices': devices,
	})


def device_list(request):
	devices, search, device_type, status = get_filtered_devices(request.GET)
	return render(request, 'devices/device_list.html', {
		'devices': devices,
		'device_total': Device.objects.count(),
		'search': search,
		'selected_type': device_type,
		'selected_status': status,
		'device_types': Device.DeviceType.choices,
		'statuses': Device.Status.choices,
		'result_count': devices.count(),
	})
from django.shortcuts import render

# Create your views here.
