from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse
from django.utils import timezone
from django.db.models import Prefetch, Q, F, ExpressionWrapper, IntegerField
from django.db.models import Count

import subprocess
import platform

from .models import (
    User, GeneralDirectorate, Directorate, Department, Office,
    Peripheral, Device, City, Area, Building, Floor, Room, Space,
    Socket, Assignment, DesktopComputer, LaptopComputer, AllInOneComputer,
    Printer, Ups, Switch, ServerComputer, Phone, CommonArea, AccessPoint
)


# ─────────────────────────────────────────────────────────────────────────────
# DASHBOARD
# ─────────────────────────────────────────────────────────────────────────────
def dashboard(request):
    # Collects a simple count for every entity type in the system.
    # Each count is passed to the template as a context variable.
    # Because we use .objects.count(), Django runs a single COUNT(*) SQL query
    # per model — fast and cheap.
    context = {
        "general_directorates_count": GeneralDirectorate.objects.count(),
        "directorates_count":         Directorate.objects.count(),
        "departments_count":          Department.objects.count(),
        "offices_count":              Office.objects.count(),
        "cities_count":               City.objects.count(),
        "areas_count":                Area.objects.count(),
        "buildings_count":            Building.objects.count(),
        "floors_count":               Floor.objects.count(),
        "rooms_count":                Room.objects.count(),
        "common_areas_count":         CommonArea.objects.count(),
        "spaces_count":               Space.objects.count(),
        "sockets_count":              Socket.objects.count(),
        "assignments_count":          Assignment.objects.count(),
        "users_count":                User.objects.count(),
        "devices_count":              Device.objects.count(),
        "peripherals_count":          Peripheral.objects.count(),
        "desktops_count":             DesktopComputer.objects.count(),
        "laptops_count":              LaptopComputer.objects.count(),
        "servers_count":              ServerComputer.objects.count(),
        "allInOnes_count":            AllInOneComputer.objects.count(),
        "printers_count":             Printer.objects.count(),
        "switches_count":             Switch.objects.count(),
        "access_points_count":        AccessPoint.objects.count(),
        "upses_count":                Ups.objects.count(),
        "phones_count":               Phone.objects.count(),
    }
    return render(request, "inventory/dashboard.html", context)


# ─────────────────────────────────────────────────────────────────────────────
# ORGANIZATIONAL STRUCTURE VIEWS
# ─────────────────────────────────────────────────────────────────────────────

def general_directorates_list(request):
    # annotate() adds computed columns to each row without fetching related objects.
    # Count('directorates', distinct=True) counts how many Directorates each
    # GeneralDirectorate has, using the related_name "directorates" defined in models.py.
    # distinct=True prevents duplicate counts when multiple JOINs are involved.
    general_directorates = GeneralDirectorate.objects.annotate(
        directorates_count=Count('directorates', distinct=True),
        departments_count=Count('directorates__departments', distinct=True),
        offices_count=Count('directorates__departments__offices', distinct=True),
        # Traverse: GeneralDirectorate → Directorates → Departments → Users
        # This works because User has related_name="users" on its department FK.
        users_count=Count('directorates__departments__users', distinct=True),
    )
    return render(request, 'inventory/general-directorates-list.html',
                  {'general_directorates': general_directorates})


def directorates_list(request):
    # select_related() performs a SQL JOIN so that general_directorate data
    # is loaded in the same query — no extra DB hit when the template accesses
    # directorate.general_directorate.name.
    directorates = Directorate.objects.select_related('general_directorate').annotate(
        departments_count=Count('departments', distinct=True),
        offices_count=Count('departments__offices', distinct=True),
        users_count=Count('departments__users', distinct=True),
    )
    return render(request, 'inventory/directorates-list.html', {'directorates': directorates})


def departments_list(request):
    departments = Department.objects.select_related(
        'directorate__general_directorate'  # Load 2 levels up in one JOIN
    ).annotate(
        offices_count=Count('offices', distinct=True),
        users_count=Count('users', distinct=True),
    )
    return render(request, 'inventory/departments-list.html', {'departments': departments})


def offices_list(request):
    offices = Office.objects.select_related(
        'department__directorate__general_directorate'  # Load 3 levels up in one JOIN
    ).annotate(
        users_count=Count('users', distinct=True),
    )
    return render(request, 'inventory/offices-list.html', {'offices': offices})


# ─────────────────────────────────────────────────────────────────────────────
# GEOGRAPHICAL STRUCTURE VIEWS
# ─────────────────────────────────────────────────────────────────────────────
# All the geographical list views follow the same pattern:
#
# PROBLEM: Devices can be in a Space (Space → Room → Floor → Building)
#          OR in a CommonArea (CommonArea → Floor → Building).
#          So to count all devices in a City/Area/Building/Floor, we must
#          follow BOTH paths and add the results together.
#
# SOLUTION:
#   1. Annotate two private counts per device type: _xxx_sp (space path)
#      and _xxx_ca (common area path), prefixed with _ to signal they are
#      intermediate values not meant for direct template use.
#   2. In a second .annotate() call, combine them with F() arithmetic:
#      desktops_count = _desktops_sp + _desktops_ca
#      This produces a single final number for the template.
#
# Why two separate .annotate() calls?
#   Django doesn't allow you to reference an annotated field in the same
#   .annotate() call that created it — you need a second one.

def cities_list(request):
    # Shorthand paths to avoid repeating long strings.
    _ca = "areas__buildings__floors__common_areas__"   # path through CommonArea
    _sp = "areas__buildings__floors__rooms__spaces__"  # path through Space

    cities = City.objects.annotate(
        areas_count=Count("areas", distinct=True),
        buildings_count=Count("areas__buildings", distinct=True),
        floors_count=Count("areas__buildings__floors", distinct=True),

        # Count each device type via the Space path
        _desktops_sp=Count(_sp + "devices__desktopcomputer", distinct=True),
        _allinones_sp=Count(_sp + "devices__allinonecomputer", distinct=True),
        _laptops_sp=Count(_sp + "devices__laptopcomputer", distinct=True),
        _printers_sp=Count(_sp + "devices__printer", distinct=True),
        _ups_sp=Count(_sp + "devices__ups", distinct=True),
        _servers_sp=Count(_sp + "devices__servercomputer", distinct=True),
        _switches_sp=Count(_sp + "devices__switch", distinct=True),
        _accesspoints_sp=Count(_sp + "devices__accesspoint", distinct=True),
        _phones_sp=Count(_sp + "devices__phone", distinct=True),
        _peripherals_sp=Count(_sp + "devices__peripherals", distinct=True),
        _sockets_sp=Count(_sp + "sockets", distinct=True),

        # Count each device type via the CommonArea path
        _desktops_ca=Count(_ca + "devices__desktopcomputer", distinct=True),
        _allinones_ca=Count(_ca + "devices__allinonecomputer", distinct=True),
        _laptops_ca=Count(_ca + "devices__laptopcomputer", distinct=True),
        _printers_ca=Count(_ca + "devices__printer", distinct=True),
        _ups_ca=Count(_ca + "devices__ups", distinct=True),
        _servers_ca=Count(_ca + "devices__servercomputer", distinct=True),
        _switches_ca=Count(_ca + "devices__switch", distinct=True),
        _accesspoints_ca=Count(_ca + "devices__accesspoint", distinct=True),
        _phones_ca=Count(_ca + "devices__phone", distinct=True),
        _peripherals_ca=Count(_ca + "devices__peripherals", distinct=True),
        _sockets_ca=Count(_ca + "sockets", distinct=True),

    ).annotate(
        # Combine both paths into a single final count for the template.
        # ExpressionWrapper is needed here to tell Django the result is an IntegerField.
        desktops_count=ExpressionWrapper(F("_desktops_sp") + F("_desktops_ca"), output_field=IntegerField()),
        allinones_count=ExpressionWrapper(F("_allinones_sp") + F("_allinones_ca"), output_field=IntegerField()),
        laptops_count=ExpressionWrapper(F("_laptops_sp") + F("_laptops_ca"), output_field=IntegerField()),
        printers_count=ExpressionWrapper(F("_printers_sp") + F("_printers_ca"), output_field=IntegerField()),
        ups_count=ExpressionWrapper(F("_ups_sp") + F("_ups_ca"), output_field=IntegerField()),
        servers_count=ExpressionWrapper(F("_servers_sp") + F("_servers_ca"), output_field=IntegerField()),
        switches_count=ExpressionWrapper(F("_switches_sp") + F("_switches_ca"), output_field=IntegerField()),
        accesspoints_count=ExpressionWrapper(F("_accesspoints_sp") + F("_accesspoints_ca"), output_field=IntegerField()),
        phones_count=ExpressionWrapper(F("_phones_sp") + F("_phones_ca"), output_field=IntegerField()),
        peripherals_count=ExpressionWrapper(F("_peripherals_sp") + F("_peripherals_ca"), output_field=IntegerField()),
        sockets_count=ExpressionWrapper(F("_sockets_sp") + F("_sockets_ca"), output_field=IntegerField()),
    )
    return render(request, "inventory/cities-list.html", {"cities": cities})


def areas_list(request):
    # Same dual-path pattern as cities_list but one level down.
    _ca = "buildings__floors__common_areas__"
    _sp = "buildings__floors__rooms__spaces__"

    areas = Area.objects.select_related("city").annotate(
        buildings_count=Count("buildings", distinct=True),
        floors_count=Count("buildings__floors", distinct=True),
        _desktops_sp=Count(_sp + "devices__desktopcomputer", distinct=True),
        _allinones_sp=Count(_sp + "devices__allinonecomputer", distinct=True),
        _laptops_sp=Count(_sp + "devices__laptopcomputer", distinct=True),
        _servers_sp=Count(_sp + "devices__servercomputer", distinct=True),
        _printers_sp=Count(_sp + "devices__printer", distinct=True),
        _ups_sp=Count(_sp + "devices__ups", distinct=True),
        _switches_sp=Count(_sp + "devices__switch", distinct=True),
        _accesspoints_sp=Count(_sp + "devices__accesspoint", distinct=True),
        _phones_sp=Count(_sp + "devices__phone", distinct=True),
        _peripherals_sp=Count(_sp + "devices__peripherals", distinct=True),
        _sockets_sp=Count(_sp + "sockets", distinct=True),
        _desktops_ca=Count(_ca + "devices__desktopcomputer", distinct=True),
        _allinones_ca=Count(_ca + "devices__allinonecomputer", distinct=True),
        _laptops_ca=Count(_ca + "devices__laptopcomputer", distinct=True),
        _servers_ca=Count(_ca + "devices__servercomputer", distinct=True),
        _printers_ca=Count(_ca + "devices__printer", distinct=True),
        _ups_ca=Count(_ca + "devices__ups", distinct=True),
        _switches_ca=Count(_ca + "devices__switch", distinct=True),
        _accesspoints_ca=Count(_ca + "devices__accesspoint", distinct=True),
        _phones_ca=Count(_ca + "devices__phone", distinct=True),
        _peripherals_ca=Count(_ca + "devices__peripherals", distinct=True),
        _sockets_ca=Count(_ca + "sockets", distinct=True),
    ).annotate(
        desktops_count=ExpressionWrapper(F("_desktops_sp") + F("_desktops_ca"), output_field=IntegerField()),
        allinones_count=ExpressionWrapper(F("_allinones_sp") + F("_allinones_ca"), output_field=IntegerField()),
        laptops_count=ExpressionWrapper(F("_laptops_sp") + F("_laptops_ca"), output_field=IntegerField()),
        servers_count=ExpressionWrapper(F("_servers_sp") + F("_servers_ca"), output_field=IntegerField()),
        printers_count=ExpressionWrapper(F("_printers_sp") + F("_printers_ca"), output_field=IntegerField()),
        ups_count=ExpressionWrapper(F("_ups_sp") + F("_ups_ca"), output_field=IntegerField()),
        switches_count=ExpressionWrapper(F("_switches_sp") + F("_switches_ca"), output_field=IntegerField()),
        accesspoints_count=ExpressionWrapper(F("_accesspoints_sp") + F("_accesspoints_ca"), output_field=IntegerField()),
        phones_count=ExpressionWrapper(F("_phones_sp") + F("_phones_ca"), output_field=IntegerField()),
        peripherals_count=ExpressionWrapper(F("_peripherals_sp") + F("_peripherals_ca"), output_field=IntegerField()),
        sockets_count=ExpressionWrapper(F("_sockets_sp") + F("_sockets_ca"), output_field=IntegerField()),
    )
    return render(request, "inventory/areas-list.html", {"areas": areas})


def buildings_list(request):
    # At the Building level the paths are shorter — no City/Area prefix needed.
    _sp = "floors__rooms__spaces__"
    _ca = "floors__common_areas__"

    buildings = Building.objects.select_related("area__city").annotate(
        floors_count=Count("floors", distinct=True),
        rooms_count=Count("floors__rooms", distinct=True),
        common_areas_count=Count("floors__common_areas", distinct=True),
        _desktops_sp=Count(_sp + "devices__desktopcomputer", distinct=True),
        _allinones_sp=Count(_sp + "devices__allinonecomputer", distinct=True),
        _laptops_sp=Count(_sp + "devices__laptopcomputer", distinct=True),
        _servers_sp=Count(_sp + "devices__servercomputer", distinct=True),
        _printers_sp=Count(_sp + "devices__printer", distinct=True),
        _ups_sp=Count(_sp + "devices__ups", distinct=True),
        _switches_sp=Count(_sp + "devices__switch", distinct=True),
        _accesspoints_sp=Count(_sp + "devices__accesspoint", distinct=True),
        _phones_sp=Count(_sp + "devices__phone", distinct=True),
        _peripherals_sp=Count(_sp + "devices__peripherals", distinct=True),
        _sockets_sp=Count(_sp + "sockets", distinct=True),
        _desktops_ca=Count(_ca + "devices__desktopcomputer", distinct=True),
        _allinones_ca=Count(_ca + "devices__allinonecomputer", distinct=True),
        _laptops_ca=Count(_ca + "devices__laptopcomputer", distinct=True),
        _servers_ca=Count(_ca + "devices__servercomputer", distinct=True),
        _printers_ca=Count(_ca + "devices__printer", distinct=True),
        _ups_ca=Count(_ca + "devices__ups", distinct=True),
        _switches_ca=Count(_ca + "devices__switch", distinct=True),
        _accesspoints_ca=Count(_ca + "devices__accesspoint", distinct=True),
        _phones_ca=Count(_ca + "devices__phone", distinct=True),
        _peripherals_ca=Count(_ca + "devices__peripherals", distinct=True),
        _sockets_ca=Count(_ca + "sockets", distinct=True),
    ).annotate(
        # At the Building level F() arithmetic is enough — no ExpressionWrapper needed.
        desktops_count=F("_desktops_sp") + F("_desktops_ca"),
        allinones_count=F("_allinones_sp") + F("_allinones_ca"),
        laptops_count=F("_laptops_sp") + F("_laptops_ca"),
        servers_count=F("_servers_sp") + F("_servers_ca"),
        printers_count=F("_printers_sp") + F("_printers_ca"),
        ups_count=F("_ups_sp") + F("_ups_ca"),
        switches_count=F("_switches_sp") + F("_switches_ca"),
        accesspoints_count=F("_accesspoints_sp") + F("_accesspoints_ca"),
        phones_count=F("_phones_sp") + F("_phones_ca"),
        peripherals_count=F("_peripherals_sp") + F("_peripherals_ca"),
        sockets_count=F("_sockets_sp") + F("_sockets_ca"),
    )
    return render(request, "inventory/buildings-list.html", {"buildings": buildings})


def floors_list(request):
    # Same dual-path pattern one level down from Building.
    _sp = "rooms__spaces__"
    _ca = "common_areas__"

    floors = Floor.objects.select_related("building__area__city").annotate(
        rooms_count=Count("rooms", distinct=True),
        common_areas_count=Count("common_areas", distinct=True),
        _desktops_sp=Count(_sp + "devices__desktopcomputer", distinct=True),
        _allinones_sp=Count(_sp + "devices__allinonecomputer", distinct=True),
        _laptops_sp=Count(_sp + "devices__laptopcomputer", distinct=True),
        _servers_sp=Count(_sp + "devices__servercomputer", distinct=True),
        _printers_sp=Count(_sp + "devices__printer", distinct=True),
        _ups_sp=Count(_sp + "devices__ups", distinct=True),
        _switches_sp=Count(_sp + "devices__switch", distinct=True),
        _accesspoints_sp=Count(_sp + "devices__accesspoint", distinct=True),
        _phones_sp=Count(_sp + "devices__phone", distinct=True),
        _peripherals_sp=Count(_sp + "devices__peripherals", distinct=True),
        _sockets_sp=Count(_sp + "sockets", distinct=True),
        _desktops_ca=Count(_ca + "devices__desktopcomputer", distinct=True),
        _allinones_ca=Count(_ca + "devices__allinonecomputer", distinct=True),
        _laptops_ca=Count(_ca + "devices__laptopcomputer", distinct=True),
        _servers_ca=Count(_ca + "devices__servercomputer", distinct=True),
        _printers_ca=Count(_ca + "devices__printer", distinct=True),
        _ups_ca=Count(_ca + "devices__ups", distinct=True),
        _switches_ca=Count(_ca + "devices__switch", distinct=True),
        _accesspoints_ca=Count(_ca + "devices__accesspoint", distinct=True),
        _phones_ca=Count(_ca + "devices__phone", distinct=True),
        _peripherals_ca=Count(_ca + "devices__peripherals", distinct=True),
        _sockets_ca=Count(_ca + "sockets", distinct=True),
    ).annotate(
        desktops_count=F("_desktops_sp") + F("_desktops_ca"),
        allinones_count=F("_allinones_sp") + F("_allinones_ca"),
        laptops_count=F("_laptops_sp") + F("_laptops_ca"),
        servers_count=F("_servers_sp") + F("_servers_ca"),
        printers_count=F("_printers_sp") + F("_printers_ca"),
        ups_count=F("_ups_sp") + F("_ups_ca"),
        switches_count=F("_switches_sp") + F("_switches_ca"),
        accesspoints_count=F("_accesspoints_sp") + F("_accesspoints_ca"),
        phones_count=F("_phones_sp") + F("_phones_ca"),
        peripherals_count=F("_peripherals_sp") + F("_peripherals_ca"),
        sockets_count=F("_sockets_sp") + F("_sockets_ca"),
    )
    return render(request, "inventory/floors-list.html", {"floors": floors})


def common_areas_list(request):
    # CommonArea is a leaf node — devices and sockets belong directly to it,
    # so no dual-path counting is needed here. Simple direct counts.
    common_areas = CommonArea.objects.select_related(
        "floor__building__area__city"
    ).annotate(
        desktops_count=Count("devices__desktopcomputer", distinct=True),
        allinones_count=Count("devices__allinonecomputer", distinct=True),
        laptops_count=Count("devices__laptopcomputer", distinct=True),
        servers_count=Count("devices__servercomputer", distinct=True),
        printers_count=Count("devices__printer", distinct=True),
        ups_count=Count("devices__ups", distinct=True),
        switches_count=Count("devices__switch", distinct=True),
        phones_count=Count("devices__phone", distinct=True),
        accesspoints_count=Count("devices__accesspoint", distinct=True),
        peripherals_count=Count("devices__peripherals", distinct=True),
        sockets_count=Count("sockets", distinct=True),
    )
    return render(request, "inventory/common-areas-list.html", {"common_areas": common_areas})


def rooms_list(request):
    # Room → Spaces → Devices. No CommonArea path needed here.
    rooms = Room.objects.select_related('floor__building__area__city').annotate(
        spaces_count=Count('spaces', distinct=True),
        desktops_count=Count('spaces__devices__desktopcomputer', distinct=True),
        allinones_count=Count('spaces__devices__allinonecomputer', distinct=True),
        laptops_count=Count('spaces__devices__laptopcomputer', distinct=True),
        servers_count=Count('spaces__devices__servercomputer', distinct=True),
        printers_count=Count('spaces__devices__printer', distinct=True),
        ups_count=Count('spaces__devices__ups', distinct=True),
        switches_count=Count('spaces__devices__switch', distinct=True),
        phones_count=Count('spaces__devices__phone', distinct=True),
        accesspoints_count=Count('spaces__devices__accesspoint', distinct=True),
        peripherals_count=Count('spaces__devices__peripherals', distinct=True),
        sockets_count=Count('spaces__sockets', distinct=True),
    )
    return render(request, 'inventory/rooms-list.html', {'rooms': rooms})


def spaces_list(request):
    # Space is a leaf node like CommonArea — devices belong directly to it.
    spaces = Space.objects.select_related('room__floor__building__area__city').annotate(
        devices_count=Count('devices', distinct=True),
        sockets_count=Count('sockets', distinct=True),
        desktops_count=Count('devices__desktopcomputer', distinct=True),
        allinones_count=Count('devices__allinonecomputer', distinct=True),
        laptops_count=Count('devices__laptopcomputer', distinct=True),
        servers_count=Count('devices__servercomputer', distinct=True),
        printers_count=Count('devices__printer', distinct=True),
        ups_count=Count('devices__ups', distinct=True),
        switches_count=Count('devices__switch', distinct=True),
        phones_count=Count('devices__phone', distinct=True),
        accesspoints_count=Count('devices__accesspoint', distinct=True),
        peripherals_count=Count('devices__peripherals', distinct=True),
    )
    return render(request, 'inventory/spaces-list.html', {'spaces': spaces})


def sockets_list(request):
    # select_related loads the full location chain in one query so the template
    # can display city/area/building without extra DB hits.
    sockets = Socket.objects.select_related(
        'space__room__floor__building__area__city',
        'common_area__floor__building__area__city',
    ).annotate(
        devices_count=Count('devices', distinct=True),
    )
    return render(request, 'inventory/sockets-list.html', {'sockets': sockets})


# ─────────────────────────────────────────────────────────────────────────────
# PEOPLE VIEWS
# ─────────────────────────────────────────────────────────────────────────────

def assignments_list(request):
    assignments = Assignment.objects.select_related(
        'user',
        'device__space__room__floor__building__area__city',
        'device__common_area',
    )
    return render(request, 'inventory/assignments-list.html', {'assignments': assignments})


def users_list(request):
    # select_related loads the full org chain in one query.
    users = User.objects.select_related(
        'department__directorate__general_directorate',
        'office',
    )
    return render(request, 'inventory/users-list.html', {'users': users})


# ─────────────────────────────────────────────────────────────────────────────
# DEVICE VIEWS
# ─────────────────────────────────────────────────────────────────────────────

def devices_list(request):
    devices = Device.objects.all()
    return render(request, "inventory/devices-list.html", {"devices": devices})


def desktops_list(request):
    # Prefetch is used instead of select_related for reverse FK relations
    # (one device → many assignments, one device → many peripherals).
    # select_related works for forward FKs (many-to-one).
    # Prefetch works for reverse FKs (one-to-many) and M2M.
    #
    # The Q filter on assignments loads only ACTIVE assignments
    # (no end date, or end date in the future).
    desktops = DesktopComputer.objects.prefetch_related(
        Prefetch(
            "device_ptr__assignments",
            queryset=Assignment.objects.filter(
                Q(end_date__isnull=True) | Q(end_date__gte=timezone.now().date())
            ).select_related("user"),
        ),
        Prefetch(
            "device_ptr__peripherals",
            queryset=Peripheral.objects.all(),
        ),
    )
    return render(request, "inventory/desktops-list.html", {
        "desktops": desktops,
        # These extra counts are passed for summary badges in the template.
        'office_count':     desktops.filter(usage_type='office').count(),
        'lab_count':        desktops.filter(usage_type='laboratory').count(),
        'warehouse_count':  desktops.filter(usage_type='warehouse').count(),
        'serverRoom_count': desktops.filter(usage_type='serverRoom').count(),
    })


def laptops_list(request):
    # select_related for the location chain (forward FK) +
    # prefetch_related for assignments and peripherals (reverse FKs).
    laptops = LaptopComputer.objects.select_related(
        'space__room__floor__building__area__city'
    ).prefetch_related(
        'device_ptr__assignments__user',
        'device_ptr__peripherals',
    )
    return render(request, 'inventory/laptops-list.html', {
        'laptops': laptops,
        'office_count':     laptops.filter(usage_type='office').count(),
        'lab_count':        laptops.filter(usage_type='laboratory').count(),
        'warehouse_count':  laptops.filter(usage_type='warehouse').count(),
        'serverRoom_count': laptops.filter(usage_type='serverRoom').count(),
    })


def servers_list(request):
    servers = ServerComputer.objects.select_related(
        'space__room__floor__building__area__city'
    ).prefetch_related('device_ptr__assignments__user')
    return render(request, 'inventory/servers-list.html', {
        'servers': servers,
        'office_count':     servers.filter(usage_type='office').count(),
        'lab_count':        servers.filter(usage_type='laboratory').count(),
        'warehouse_count':  servers.filter(usage_type='warehouse').count(),
        'serverRoom_count': servers.filter(usage_type='serverRoom').count(),
    })


def allInOnes_list(request):
    allinones = AllInOneComputer.objects.select_related(
        'space__room__floor__building__area__city'
    ).prefetch_related(
        'device_ptr__assignments__user',
        'device_ptr__peripherals',
    )
    return render(request, 'inventory/allInOnes-list.html', {
        'allinones': allinones,
        'office_count':     allinones.filter(usage_type='office').count(),
        'lab_count':        allinones.filter(usage_type='laboratory').count(),
        'warehouse_count':  allinones.filter(usage_type='warehouse').count(),
        'serverRoom_count': allinones.filter(usage_type='serverRoom').count(),
    })


def printers_list(request):
    printers = Printer.objects.select_related(
        'space__room__floor__building__area__city'
    ).prefetch_related('device_ptr__assignments__user')
    return render(request, 'inventory/printers-list.html', {
        'printers': printers,
        'office_count':     printers.filter(usage_type='office').count(),
        'lab_count':        printers.filter(usage_type='laboratory').count(),
        'warehouse_count':  printers.filter(usage_type='warehouse').count(),
        'serverRoom_count': printers.filter(usage_type='serverRoom').count(),
    })


def upses_list(request):
    upses = Ups.objects.select_related(
        'space__room__floor__building__area__city'
    ).prefetch_related('device_ptr__assignments__user')
    return render(request, 'inventory/upses-list.html', {
        'upses': upses,
        'office_count':     upses.filter(usage_type='office').count(),
        'lab_count':        upses.filter(usage_type='laboratory').count(),
        'warehouse_count':  upses.filter(usage_type='warehouse').count(),
        'serverRoom_count': upses.filter(usage_type='serverRoom').count(),
    })


def peripherals_list(request):
    peripherals = Peripheral.objects.select_related(
        'device__space__room__floor__building__area__city'
    )
    return render(request, 'inventory/peripherals-list.html', {'peripherals': peripherals})


def switches_list(request):
    switches = Switch.objects.select_related(
        'space__room__floor__building__area__city'
    ).prefetch_related('device_ptr__assignments__user')
    return render(request, 'inventory/switches-list.html', {
        'switches': switches,
        'office_count':     switches.filter(usage_type='office').count(),
        'lab_count':        switches.filter(usage_type='laboratory').count(),
        'warehouse_count':  switches.filter(usage_type='warehouse').count(),
        'serverRoom_count': switches.filter(usage_type='serverRoom').count(),
    })


def access_points_list(request):
    accesspoints = AccessPoint.objects.select_related(
        'space__room__floor__building__area__city'
    ).prefetch_related('device_ptr__assignments__user')
    return render(request, 'inventory/access-points-list.html', {
        'accesspoints': accesspoints,
        'office_count':     accesspoints.filter(usage_type='office').count(),
        'lab_count':        accesspoints.filter(usage_type='laboratory').count(),
        'warehouse_count':  accesspoints.filter(usage_type='warehouse').count(),
        'serverRoom_count': accesspoints.filter(usage_type='serverRoom').count(),
    })


def phones_list(request):
    phones = Phone.objects.select_related(
        'space__room__floor__building__area__city'
    ).prefetch_related('device_ptr__assignments__user')
    return render(request, 'inventory/phones-list.html', {
        'phones': phones,
        'office_count':     phones.filter(usage_type='office').count(),
        'lab_count':        phones.filter(usage_type='laboratory').count(),
        'warehouse_count':  phones.filter(usage_type='warehouse').count(),
        'serverRoom_count': phones.filter(usage_type='serverRoom').count(),
    })


# ─────────────────────────────────────────────────────────────────────────────
# UTILITY VIEWS
# ─────────────────────────────────────────────────────────────────────────────

def queries_list(request):
    return render(request, "inventory/queries-list.html")


def map(request):
    return render(request, "inventory/map.html")


def ping_device(request):
    """
    Pings a device IP address and reports whether it is reachable.
    The IP is passed as a GET parameter: /ping/?ip=192.168.1.1
    Uses the system's ping command — works on both Windows and Linux/macOS.
    """
    ip = request.GET.get("ip")

    if not ip:
        return render(request, "ping_result.html",
                      {"ip": None, "reachable": None, "output": "No IP provided."})

    # Windows uses -n for count, Linux/macOS use -c.
    param = "-n" if platform.system().lower() == "windows" else "-c"

    ping = subprocess.run(
        ["ping", param, "1", ip],  # Send exactly 1 ping packet
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    # returncode 0 means ping got a reply — device is reachable.
    reachable = ping.returncode == 0

    return render(request, "inventory/ping_result.html",
                  {"ip": ip, "reachable": reachable, "output": ping.stdout})