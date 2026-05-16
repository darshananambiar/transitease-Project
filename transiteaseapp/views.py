from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.urls import reverse_lazy
from django.http import JsonResponse, HttpResponse
from django.views.generic import ListView, CreateView, UpdateView, DetailView, TemplateView
from django.urls import reverse_lazy
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from django.db import models
from django.db.models import When, Case, Q
from django.conf import settings
from django.core.paginator import Paginator
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from datetime import datetime, timedelta
import json
import time
import random
import uuid
from .models import UrgentRequest, TripState

try:
    import qrcode
    from io import BytesIO
    import base64
except ImportError:
    qrcode = None

from .models import User, Bus, Route, Stop, Schedule, TicketType, Ticket, Payment, Complaint, DelayReport, Feedback, BusStopPricing, Notification, NotificationRecipient, DriverProfile
from .forms import CustomUserCreationForm, UserLoginForm, ComplaintForm, DelayReportForm, FeedbackForm

# Home Page View
def home_view(request):
    if request.user.is_authenticated:
        return redirect_dashboard(request.user)
    return render(request, 'transiteaseapp/home.html')

# Authentication Views
def login_view(request):
    if request.user.is_authenticated:
        return redirect_dashboard(request.user)
    
    if request.method == 'POST':
        form = UserLoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']
            user = authenticate(username=username, password=password)
            if user:
                login(request, user)
                messages.success(request, f'Welcome back, {user.username}!')
                return redirect_dashboard(user)
            else:
                messages.error(request, 'Invalid username or password.')
    else:
        form = UserLoginForm()
    
    return render(request, 'transiteaseapp/login.html', {'form': form})

def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('login')

def redirect_dashboard(user):
    if user.role == 'admin':
        return redirect('admin_dashboard')
    elif user.role == 'driver':
        return redirect('driver_dashboard')
    elif user.role == 'assistance':
        return redirect('assistance_dashboard')
    else:
        return redirect('passenger_dashboard')

def register_view(request):
    if request.user.is_authenticated:
        return redirect_dashboard(request.user)
    
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.role = 'passenger'
            user.is_verified = True
            user.save()
            messages.success(request, 'Registration successful! Please login.')
            return redirect('login')
    else:
        form = CustomUserCreationForm()
    
    return render(request, 'transiteaseapp/register.html', {'form': form})

# Base Dashboard View
@login_required
def dashboard_view(request):
    return redirect_dashboard(request.user)

# Admin Dashboard
@login_required
def admin_dashboard(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    context = {
        'total_buses': Bus.objects.count(),
        'active_routes': Route.objects.filter(status='active').count(),
        'total_drivers': User.objects.filter(role='driver').count(),
        'pending_complaints': Complaint.objects.filter(status='pending').count(),
        'today_schedules': Schedule.objects.filter(departure_time__date=timezone.now().date()).count(),
        'recent_complaints': Complaint.objects.all().order_by('-created_at')[:5],
        'total_feedback': Feedback.objects.count(),
        'new_feedback': Feedback.objects.filter(status='new').count(),
        'avg_rating': Feedback.objects.aggregate(avg_rating=models.Avg('rating'))['avg_rating'] or 0,
        'recent_feedback': Feedback.objects.all().order_by('-created_at')[:5],
    }
    return render(request, 'transiteaseapp/admin/dashboard.html', context)

# Driver Dashboard
@login_required
def driver_dashboard(request):
    if request.user.role != 'driver':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    driver_schedules = Schedule.objects.filter(
        assigned_driver=request.user,
        departure_time__date__gte=timezone.now().date()
    ).order_by('departure_time')[:5]
    
    # Get assigned bus directly from Bus model
    assigned_bus = None
    try:
        assigned_bus = Bus.objects.get(driver=request.user)
        print(f"DEBUG: Found assigned bus {assigned_bus.bus_number} for driver {request.user.username}")
    except Bus.DoesNotExist:
        print(f"DEBUG: No bus assigned to driver {request.user.username}")
        assigned_bus = None
    
    context = {
        'schedules': driver_schedules,
        'assigned_bus': assigned_bus,
    }
    return render(request, 'transiteaseapp/driver/dashboard.html', context)

@login_required
def passenger_bookings(request):
    if request.user.role not in ['driver', 'assistance']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Get assigned bus
    assigned_bus = None
    try:
        if request.user.role == 'driver':
            assigned_bus = Bus.objects.get(driver=request.user)
        elif request.user.role == 'assistance':
            # For assistance staff, get any active bus
            assigned_bus = Bus.objects.filter(status='active').first()
    except Bus.DoesNotExist:
        assigned_bus = None
    
    # Get available routes
    available_routes = Route.objects.all().order_by('name')
    
    # Get selected route from GET parameter
    selected_route_id = request.GET.get('route')
    selected_route = None
    
    if selected_route_id:
        try:
            selected_route = Route.objects.get(id=selected_route_id)
        except Route.DoesNotExist:
            selected_route = None
    
    # Get today's bookings for the selected route
    from django.utils import timezone
    today_bookings = []
    
    if selected_route:
        # Get schedules for this route (remove date filter for debugging)
        today_schedules = Schedule.objects.filter(
            route=selected_route
        ).order_by('departure_time')
        
        # Get tickets for these schedules
        if today_schedules:
            schedule_ids = [s.id for s in today_schedules]
            today_bookings = Ticket.objects.filter(
                schedule__in=schedule_ids
            ).select_related('passenger').order_by('booked_at')
    elif assigned_bus:
        # Default: get bookings for assigned bus (remove date filter for debugging)
        today_schedules = Schedule.objects.filter(
            bus=assigned_bus
        ).order_by('departure_time')
        
        if today_schedules:
            schedule_ids = [s.id for s in today_schedules]
            today_bookings = Ticket.objects.filter(
                schedule__in=schedule_ids
            ).select_related('passenger').order_by('booked_at')
    
    # Debug: Add print statements to check data
    print(f"Selected route: {selected_route}")
    print(f"Assigned bus: {assigned_bus}")
    print(f"Schedules found: {len(today_schedules) if 'today_schedules' in locals() else 0}")
    print(f"Bookings found: {len(today_bookings)}")
    
    # If no bookings found, try to get all tickets for debugging
    if len(today_bookings) == 0:
        all_tickets = Ticket.objects.all().select_related('passenger', 'schedule', 'route')
        print(f"Total tickets in system: {len(all_tickets)}")
        for ticket in all_tickets[:3]:  # Show first 3 tickets
            print(f"Ticket: {ticket.booking_id}, Passenger: {ticket.passenger.username}, Route: {ticket.route.name if ticket.route else 'No route'}")
    
    context = {
        'assigned_bus': assigned_bus,
        'bookings': today_bookings,
        'available_routes': available_routes,
        'selected_route': selected_route,
    }
    
    # Render different templates based on user role
    if request.user.role == 'driver':
        return render(request, 'transiteaseapp/driver/passenger_bookings.html', context)
    else:  # assistance
        return render(request, 'transiteaseapp/assistance/passenger_bookings.html', context)

# Assistance Dashboard
@login_required
def assistance_dashboard(request):
    if request.user.role != 'assistance':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Get complaints assigned to this user
    user_complaints = Complaint.objects.filter(assigned_to=request.user)
    
    context = {
        'assigned_complaints': user_complaints.order_by('-created_at')[:5],
        'pending_complaints': user_complaints.filter(status='pending').count(),
        'in_progress_complaints': user_complaints.filter(status='in_progress').count(),
        'resolved_complaints': user_complaints.filter(status='resolved').count(),
        'total_complaints': user_complaints.count(),
        'active_buses': Bus.objects.filter(status='active').count(),
    }
    return render(request, 'transiteaseapp/assistance/dashboard.html', context)

# Passenger Dashboard
@login_required
def passenger_dashboard(request):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    from django.utils import timezone
    import datetime
    
    user_tickets = Ticket.objects.filter(passenger=request.user).order_by('-booked_at')[:5]
    
    # Check if scheduled time is over and mark tickets as expired
    for ticket in user_tickets:
        if ticket.schedule and ticket.status == 'paid':
            # Check if departure time has passed
            if ticket.schedule.departure_time < timezone.now():
                ticket.status = 'expired'
                ticket.save()
        elif ticket.status == 'paid' and not ticket.schedule:
            # If no schedule, check journey date (end of day)
            journey_end = datetime.datetime.combine(ticket.journey_date, datetime.time.max)
            if timezone.make_aware(journey_end) < timezone.now():
                ticket.status = 'expired'
                ticket.save()
    
    # Get notification count for the passenger
    unread_notifications = NotificationRecipient.objects.filter(
        recipient=request.user,
        status='sent'
    ).count()
    
    context = {
        'tickets': user_tickets,
        'active_tickets': Ticket.objects.filter(passenger=request.user, status='paid').count(),
        'unread_notifications': unread_notifications,
        'feedback_form': FeedbackForm(),
    }
    return render(request, 'transiteaseapp/passenger/dashboard.html', context)

# Bus Management (Admin)
@login_required
def bus_list(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    buses = Bus.objects.select_related('driver').all()
    return render(request, 'transiteaseapp/admin/bus_list.html', {'buses': buses})

@login_required
def bus_create(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        bus_number = request.POST.get('bus_number')
        license_plate = request.POST.get('license_plate')
        capacity = request.POST.get('capacity')
        bus_type = request.POST.get('bus_type')
        driver_id = request.POST.get('driver')
        
        # Handle driver assignment
        driver = None
        if driver_id:
            try:
                driver = User.objects.get(id=driver_id, role='driver')
            except User.DoesNotExist:
                driver = None
        
        Bus.objects.create(
            bus_number=bus_number,
            license_plate=license_plate,
            capacity=capacity,
            bus_type=bus_type,
            driver=driver
        )
        messages.success(request, 'Bus created successfully.')
        return redirect('bus_list')
    
    # Get available drivers for the form
    available_drivers = User.objects.filter(role='driver')
    return render(request, 'transiteaseapp/admin/bus_form.html', {'available_drivers': available_drivers})

@login_required
def bus_edit(request, bus_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    bus = get_object_or_404(Bus, id=bus_id)
    
    if request.method == 'POST':
        bus.bus_number = request.POST.get('bus_number')
        bus.license_plate = request.POST.get('license_plate')
        bus.capacity = request.POST.get('capacity')
        bus.bus_type = request.POST.get('bus_type')
        bus.status = request.POST.get('status')
        driver_id = request.POST.get('driver')
        
        # Handle driver assignment
        if driver_id:
            try:
                driver = User.objects.get(id=driver_id, role='driver')
                bus.driver = driver
            except User.DoesNotExist:
                bus.driver = None
        else:
            bus.driver = None
        
        bus.save()
        messages.success(request, 'Bus updated successfully.')
        return redirect('bus_list')
    
    # Get available drivers for the form
    available_drivers = User.objects.filter(role='driver')
    return render(request, 'transiteaseapp/admin/bus_form.html', {'bus': bus, 'available_drivers': available_drivers})

@login_required
def bus_delete(request, bus_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    bus = get_object_or_404(Bus, id=bus_id)
    bus.delete()
    messages.success(request, 'Bus deleted successfully.')
    return redirect('bus_list')

# Route Management (Admin)
@login_required
def route_list(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    routes = Route.objects.all()
    return render(request, 'transiteaseapp/admin/route_list.html', {'routes': routes})

@login_required
def route_create(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        name = request.POST.get('name')
        start_point = request.POST.get('start_point')
        end_point = request.POST.get('end_point')
        distance = request.POST.get('distance')
        estimated_time = request.POST.get('estimated_time')
        base_fare = request.POST.get('base_fare')
        
        Route.objects.create(
            name=name,
            start_point=start_point,
            end_point=end_point,
            distance=distance,
            estimated_time=estimated_time,
            base_fare=base_fare
        )
        messages.success(request, 'Route created successfully.')
        return redirect('route_list')
    
    return render(request, 'transiteaseapp/admin/route_form.html')

@login_required
def route_edit(request, route_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    route = get_object_or_404(Route, id=route_id)
    
    if request.method == 'POST':
        route.name = request.POST.get('name')
        route.start_point = request.POST.get('start_point')
        route.end_point = request.POST.get('end_point')
        route.distance = request.POST.get('distance')
        route.estimated_time = request.POST.get('estimated_time')
        route.base_fare = request.POST.get('base_fare')
        route.status = request.POST.get('status')
        route.save()
        messages.success(request, 'Route updated successfully.')
        return redirect('route_list')
    
    return render(request, 'transiteaseapp/admin/route_form.html', {'route': route})

@login_required
def route_delete(request, route_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    route = get_object_or_404(Route, id=route_id)
    route.delete()
    messages.success(request, 'Route deleted successfully.')
    return redirect('route_list')

# Stop Management (Admin)
@login_required
def stop_list(request, route_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    route = get_object_or_404(Route, id=route_id)
    stops = route.stops.all().order_by('stop_order')
    
    return render(request, 'transiteaseapp/admin/stop_list.html', {
        'route': route,
        'stops': stops
    })

@login_required
def stop_create(request, route_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    route = get_object_or_404(Route, id=route_id)
    
    if request.method == 'POST':
        name = request.POST.get('name')
        latitude = request.POST.get('latitude')
        longitude = request.POST.get('longitude')
        stop_order = request.POST.get('stop_order')
        arrival_time_offset = request.POST.get('arrival_time_offset')
        
        Stop.objects.create(
            name=name,
            latitude=latitude,
            longitude=longitude,
            route=route,
            stop_order=stop_order,
            arrival_time_offset=arrival_time_offset
        )
        messages.success(request, 'Stop added successfully.')
        return redirect('stop_list', route_id=route_id)
    
    return render(request, 'transiteaseapp/admin/stop_form.html', {
        'route': route,
        'action': 'Create'
    })

@login_required
def stop_edit(request, route_id, stop_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    route = get_object_or_404(Route, id=route_id)
    stop = get_object_or_404(Stop, id=stop_id, route=route)
    
    if request.method == 'POST':
        stop.name = request.POST.get('name')
        stop.latitude = request.POST.get('latitude')
        stop.longitude = request.POST.get('longitude')
        stop.stop_order = request.POST.get('stop_order')
        stop.arrival_time_offset = request.POST.get('arrival_time_offset')
        stop.save()
        messages.success(request, 'Stop updated successfully.')
        return redirect('stop_list', route_id=route_id)
    
    return render(request, 'transiteaseapp/admin/stop_form.html', {
        'route': route,
        'stop': stop,
        'action': 'Edit'
    })

@login_required
def stop_delete(request, route_id, stop_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    route = get_object_or_404(Route, id=route_id)
    stop = get_object_or_404(Stop, id=stop_id, route=route)
    stop.delete()
    messages.success(request, 'Stop deleted successfully.')
    return redirect('stop_list', route_id=route_id)

# User Management (Admin)
@login_required
def user_list(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    users = User.objects.all()
    return render(request, 'transiteaseapp/admin/user_list.html', {'users': users})

@login_required
def user_create(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        first_name = request.POST.get('first_name')
        last_name = request.POST.get('last_name')
        role = request.POST.get('role')
        password = request.POST.get('password')
        
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            role=role,
            is_verified=True
        )
        messages.success(request, 'User created successfully.')
        return redirect('user_list')
    
    return render(request, 'transiteaseapp/admin/user_form.html')

@login_required
def user_edit(request, user_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    user = get_object_or_404(User, id=user_id)
    
    if request.method == 'POST':
        user.email = request.POST.get('email')
        user.first_name = request.POST.get('first_name')
        user.last_name = request.POST.get('last_name')
        user.role = request.POST.get('role')
        user.phone = request.POST.get('phone')
        user.address = request.POST.get('address')
        user.save()
        messages.success(request, 'User updated successfully.')
        return redirect('user_list')
    
    return render(request, 'transiteaseapp/admin/user_form.html', {'user': user})

@login_required
def user_delete(request, user_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    user = get_object_or_404(User, id=user_id)
    user.delete()
    messages.success(request, 'User deleted successfully.')
    return redirect('user_list')

# Schedule Management (Admin)
@login_required
def schedule_list(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    schedules = Schedule.objects.all().order_by('-departure_time')
    return render(request, 'transiteaseapp/admin/schedule_list.html', {'schedules': schedules})

@login_required
def schedule_create(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        bus_id = request.POST.get('bus')
        route_id = request.POST.get('route')
        driver_id = request.POST.get('driver')
        assistance_id = request.POST.get('assistance')
        departure_time = request.POST.get('departure_time')
        arrival_time = request.POST.get('arrival_time')
        
        bus = get_object_or_404(Bus, id=bus_id)
        route = get_object_or_404(Route, id=route_id)
        driver = get_object_or_404(User, id=driver_id) if driver_id else None
        assistance = get_object_or_404(User, id=assistance_id) if assistance_id else None
        
        Schedule.objects.create(
            bus=bus,
            route=route,
            assigned_driver=driver,
            assistance=assistance,
            departure_time=departure_time,
            arrival_time=arrival_time
        )
        messages.success(request, 'Schedule created successfully.')
        return redirect('schedule_list')
    
    buses = Bus.objects.filter(status='active')
    routes = Route.objects.filter(status='active')
    drivers = User.objects.filter(role='driver')
    assistance_staff = User.objects.filter(role='assistance')
    
    return render(request, 'transiteaseapp/admin/schedule_form.html', {
        'buses': buses,
        'routes': routes,
        'drivers': drivers,
        'assistance_staff': assistance_staff
    })

@login_required
def schedule_edit(request, schedule_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    schedule = get_object_or_404(Schedule, id=schedule_id)
    
    if request.method == 'POST':
        schedule.bus = get_object_or_404(Bus, id=request.POST.get('bus'))
        schedule.route = get_object_or_404(Route, id=request.POST.get('route'))
        driver_id = request.POST.get('driver')
        assistance_id = request.POST.get('assistance')
        schedule.assigned_driver = get_object_or_404(User, id=driver_id) if driver_id else None
        schedule.assistance = get_object_or_404(User, id=assistance_id) if assistance_id else None
        schedule.departure_time = request.POST.get('departure_time')
        schedule.arrival_time = request.POST.get('arrival_time')
        schedule.status = request.POST.get('status')
        schedule.save()
        messages.success(request, 'Schedule updated successfully.')
        return redirect('schedule_list')
    
    buses = Bus.objects.filter(status='active')
    routes = Route.objects.filter(status='active')
    drivers = User.objects.filter(role='driver')
    assistance_staff = User.objects.filter(role='assistance')
    
    return render(request, 'transiteaseapp/admin/schedule_form.html', {
        'schedule': schedule,
        'buses': buses,
        'routes': routes,
        'drivers': drivers,
        'assistance_staff': assistance_staff
    })

@login_required
def schedule_delete(request, schedule_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    schedule = get_object_or_404(Schedule, id=schedule_id)
    schedule.delete()
    messages.success(request, 'Schedule deleted successfully.')
    return redirect('schedule_list')

# Reports Dashboard (Admin)
@login_required
def reports_dashboard(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    total_complaints = Complaint.objects.count()
    resolved_complaints = Complaint.objects.filter(status='resolved').count()
    pending_complaints = Complaint.objects.filter(status='pending').count()
    in_progress_complaints = Complaint.objects.filter(status='in_progress').count()
    closed_complaints = Complaint.objects.filter(status='closed').count()
    
    # Calculate resolution rate
    if total_complaints > 0:
        resolution_rate = int((resolved_complaints / total_complaints) * 100)
    else:
        resolution_rate = 0
    
    context = {
        'total_buses': Bus.objects.count(),
        'active_routes': Route.objects.filter(status='active').count(),
        'total_users': User.objects.count(),
        'total_complaints': total_complaints,
        'resolved_complaints': resolved_complaints,
        'pending_complaints': pending_complaints,
        'in_progress_complaints': in_progress_complaints,
        'closed_complaints': closed_complaints,
        'today_schedules': Schedule.objects.filter(departure_time__date=timezone.now().date()).count(),
        'resolution_rate': resolution_rate,
    }
    return render(request, 'transiteaseapp/admin/reports.html', context)

# Additional Views
@login_required
def complaint_detail(request, complaint_id):
    if request.user.role not in ['admin', 'assistance']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    complaint = get_object_or_404(Complaint, complaint_id=complaint_id)
    return render(request, 'transiteaseapp/admin/complaint_detail.html', {'complaint': complaint})

@login_required
def complaint_assign(request, complaint_id):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    complaint = get_object_or_404(Complaint, complaint_id=complaint_id)
    
    if request.method == 'POST':
        assigned_to_id = request.POST.get('assigned_to')
        if assigned_to_id:
            assigned_to = get_object_or_404(User, id=assigned_to_id)
            complaint.assigned_to = assigned_to
            complaint.status = 'in_progress'
            complaint.save()
            messages.success(request, 'Complaint assigned successfully.')
        else:
            messages.error(request, 'Please select a staff member to assign.')
        
        return redirect('complaint_detail', complaint_id=complaint_id)
    
    # GET request - show assignment form
    available_staff = User.objects.filter(role__in=['admin', 'assistance']).order_by('role', 'first_name')
    
    return render(request, 'transiteaseapp/admin/complaint_assign.html', {
        'complaint': complaint,
        'available_staff': available_staff
    })

@login_required
def driver_schedules(request):
    if request.user.role != 'driver':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    schedules = Schedule.objects.filter(
        assigned_driver=request.user
    ).order_by('-departure_time')
    
    return render(request, 'transiteaseapp/driver/schedules.html', {'schedules': schedules})

@login_required
def driver_profile(request):
    if request.user.role != 'driver':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Get or create driver profile
    driver_profile, created = DriverProfile.objects.get_or_create(
        user=request.user,
        defaults={
            'license_number': f'DRV{request.user.id:06d}',
            'license_type': 'commercial',
            'years_of_experience': 0,
        }
    )
    
    # Get current assignments
    current_bus = driver_profile.current_bus
    assigned_routes = driver_profile.assigned_routes
    today_schedule = driver_profile.today_schedule
    
    # Get performance statistics
    recent_trips = Schedule.objects.filter(
        assigned_driver=request.user,
        status='completed'
    ).order_by('-departure_time')[:10]
    
    # Get delay reports
    delay_reports = DelayReport.objects.filter(
        driver=request.user
    ).order_by('-reported_at')[:5]
    
    # Calculate statistics
    total_completed_trips = driver_profile.completed_trips_count
    total_delay_reports = driver_profile.delay_reports_count
    on_time_performance = driver_profile.on_time_performance
    
    context = {
        'driver_profile': driver_profile,
        'current_bus': current_bus,
        'assigned_routes': assigned_routes,
        'today_schedule': today_schedule,
        'recent_trips': recent_trips,
        'delay_reports': delay_reports,
        'total_completed_trips': total_completed_trips,
        'total_delay_reports': total_delay_reports,
        'on_time_performance': on_time_performance,
    }
    
    return render(request, 'transiteaseapp/driver/profile.html', context)

@login_required
def assistance_complaints(request):
    if request.user.role != 'assistance':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Show all complaints for assistance staff to see and claim
    complaints = Complaint.objects.all().order_by('-created_at')
    
    # Calculate statistics
    pending_count = complaints.filter(status='pending').count()
    in_progress_count = complaints.filter(status='in_progress').count()
    resolved_count = complaints.filter(status='resolved').count()
    assigned_to_me_count = complaints.filter(assigned_to=request.user).count()
    
    # Get staff members for reassignment (excluding current user)
    staff_members = User.objects.filter(
        role__in=['admin', 'assistance'], 
        is_active=True
    ).exclude(id=request.user.id)
    
    context = {
        'complaints': complaints,
        'pending_complaints': pending_count,
        'in_progress_complaints': in_progress_count,
        'resolved_complaints': resolved_count,
        'assigned_to_me_count': assigned_to_me_count,
        'staff_members': staff_members,
    }
    
    return render(request, 'transiteaseapp/assistance/complaints.html', context)

@login_required
def claim_complaint(request, complaint_id):
    if request.user.role != 'assistance':
        return JsonResponse({'error': 'Access denied'}, status=403)
    
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request method'}, status=405)
    
    try:
        complaint = Complaint.objects.get(complaint_id=complaint_id)
        
        # Check if complaint is already assigned
        if complaint.assigned_to:
            return JsonResponse({'error': 'Complaint is already assigned'}, status=400)
        
        # Assign to current assistance staff
        complaint.assigned_to = request.user
        complaint.status = 'in_progress'
        complaint.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Complaint claimed successfully'
        })
        
    except Complaint.DoesNotExist:
        return JsonResponse({'error': 'Complaint not found'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def reassign_complaint(request, complaint_id):
    if request.user.role not in ['admin', 'assistance']:
        return JsonResponse({'error': 'Access denied'}, status=403)
    
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request method'}, status=405)
    
    try:
        complaint = Complaint.objects.get(complaint_id=complaint_id)
        
        # Check permissions
        if request.user.role == 'assistance' and complaint.assigned_to != request.user:
            return JsonResponse({'error': 'You can only reassign complaints assigned to you'}, status=403)
        
        new_assignee_id = request.POST.get('assign_to')
        if not new_assignee_id:
            return JsonResponse({'error': 'Please select a staff member'}, status=400)
        
        new_assignee = User.objects.get(id=new_assignee_id, role__in=['admin', 'assistance'], is_active=True)
        
        # Reassign the complaint
        complaint.assigned_to = new_assignee
        complaint.status = 'pending'  # Reset to pending for new assignee
        complaint.save()
        
        return JsonResponse({
            'success': True,
            'message': f'Complaint reassigned to {new_assignee.username}'
        })
        
    except Complaint.DoesNotExist:
        return JsonResponse({'error': 'Complaint not found'}, status=404)
    except User.DoesNotExist:
        return JsonResponse({'error': 'Staff member not found'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def assistance_ticket_search(request):
    if request.user.role != 'assistance':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    tickets = Ticket.objects.all().select_related('passenger', 'route', 'from_stop', 'to_stop', 'schedule', 'schedule__bus')
    routes = Route.objects.all()
    
    # Apply filters
    passenger_name = request.GET.get('passenger_name')
    phone = request.GET.get('phone')
    email = request.GET.get('email')
    route_id = request.GET.get('route')
    bus_number = request.GET.get('bus_number')
    journey_date = request.GET.get('journey_date')
    booking_id = request.GET.get('booking_id')
    status = request.GET.get('status')
    
    if passenger_name:
        tickets = tickets.filter(passenger__username__icontains=passenger_name)
    
    if phone:
        tickets = tickets.filter(passenger__phone__icontains=phone)
    
    if email:
        tickets = tickets.filter(passenger__email__icontains=email)
    
    if route_id:
        tickets = tickets.filter(route_id=route_id)
    
    if bus_number:
        tickets = tickets.filter(schedule__bus__bus_number__icontains=bus_number)
    
    if journey_date:
        tickets = tickets.filter(journey_date=journey_date)
    
    if booking_id:
        tickets = tickets.filter(booking_id__icontains=booking_id)
    
    if status:
        tickets = tickets.filter(status=status)
    
    # Order by most recent
    tickets = tickets.order_by('-booked_at')
    
    context = {
        'tickets': tickets,
        'routes': routes,
    }
    
    return render(request, 'transiteaseapp/assistance/ticket_search.html', context)

@login_required
def assistance_bus_passengers(request):
    if request.user.role != 'assistance':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    from datetime import date, timedelta
    today = date.today()
    
    # Get active buses
    active_buses = Bus.objects.filter(status='active').select_related('driver').order_by('bus_number')
    
    # Prepare passenger data for each bus
    bus_passengers = {}
    
    for bus in active_buses:
        # Get tickets for this bus (through schedules)
        tickets = Ticket.objects.filter(
            schedule__bus=bus,
            journey_date__gte=today  # Show today and future tickets
        ).select_related(
            'passenger', 'route', 'from_stop', 'to_stop', 'schedule'
        ).order_by('journey_date', 'schedule__departure_time')
        
        # Convert to JSON-serializable format
        passengers_data = []
        for ticket in tickets:
            passengers_data.append({
                'booking_id': str(ticket.booking_id),
                'passenger_name': ticket.passenger.get_full_name() or ticket.passenger.username,
                'passenger_username': ticket.passenger.username,
                'passenger_phone': getattr(ticket.passenger, 'phone', ''),
                'passenger_email': getattr(ticket.passenger, 'email', ''),
                'route_name': ticket.route.name,
                'from_stop': ticket.from_stop.name,
                'to_stop': ticket.to_stop.name,
                'journey_date': ticket.journey_date.strftime('%Y-%m-%d'),
                'journey_time': ticket.schedule.departure_time.strftime('%H:%M') if ticket.schedule else '',
                'status': ticket.status,
                'price': str(ticket.price)
            })
        
        bus_passengers[str(bus.id)] = passengers_data
    
    context = {
        'active_buses': active_buses,
        'bus_passengers': json.dumps(bus_passengers),
        'today': today.strftime('%Y-%m-%d')
    }
    
    return render(request, 'transiteaseapp/assistance/bus_passengers.html', context)

@login_required
def assistance_today_tickets(request):
    if request.user.role != 'assistance':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    from datetime import date
    today = date.today()
    
    # Get today's tickets
    tickets = Ticket.objects.filter(journey_date=today).select_related(
        'passenger', 'route', 'from_stop', 'to_stop', 'schedule', 'schedule__bus'
    ).order_by('-booked_at')
    
    # Calculate statistics
    total_today = tickets.count()
    active_today = tickets.filter(status='paid').count()
    used_today = tickets.filter(status='used').count()
    cancelled_today = tickets.filter(status='cancelled').count()
    
    # Get routes for filtering
    routes = Route.objects.all()
    
    context = {
        'tickets': tickets,
        'total_today': total_today,
        'active_today': active_today,
        'used_today': used_today,
        'cancelled_today': cancelled_today,
        'routes': routes,
    }
    
    return render(request, 'transiteaseapp/assistance/today_tickets.html', context)

@login_required
def assistance_ticket_verification(request):
    if request.user.role != 'assistance':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Get active buses for display
    active_buses = Bus.objects.filter(status='active').order_by('bus_number')[:10]
    
    context = {
        'active_buses': active_buses,
    }
    
    return render(request, 'transiteaseapp/assistance/ticket_verification.html', context)

@login_required
def communication_center(request):
    if request.user.role != 'assistance':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    return render(request, 'transiteaseapp/assistance/communication.html')

@login_required
def send_communication_notification(request):
    if request.user.role != 'assistance':
        return JsonResponse({'error': 'Access denied'}, status=403)
    
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request method'}, status=405)
    
    try:
        subject = request.POST.get('subject', '')
        message = request.POST.get('message', '')
        priority = request.POST.get('priority', 'normal')
        
        if not subject or not message:
            return JsonResponse({'error': 'Subject and message are required'}, status=400)
        
        # Create notification
        notification = Notification.objects.create(
            notification_type='general',
            title=subject,
            message=message,
            created_by=request.user,
            priority=priority
        )
        
        # Get all passengers
        passengers = User.objects.filter(role='passenger', is_active=True)
        
        # Create notification recipients for all passengers
        recipient_count = 0
        for passenger in passengers:
            NotificationRecipient.objects.create(
                notification=notification,
                recipient=passenger,
                delivery_method='app'
            )
            recipient_count += 1
        
        return JsonResponse({
            'success': True,
            'message': f'Notification sent to {recipient_count} passengers',
            'recipient_count': recipient_count
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def complaint_update_status(request, complaint_id):
    if request.user.role not in ['admin', 'assistance']:
        return JsonResponse({'error': 'Access denied'}, status=403)
    
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request method'}, status=405)
    
    try:
        complaint = Complaint.objects.get(complaint_id=complaint_id)
        
        # Check if user is assigned to this complaint or is admin
        if request.user.role != 'admin' and complaint.assigned_to != request.user:
            return JsonResponse({'error': 'You can only update complaints assigned to you'}, status=403)
        
        new_status = request.POST.get('status')
        admin_response = request.POST.get('admin_response', '')
        
        if new_status not in ['pending', 'in_progress', 'resolved', 'closed']:
            return JsonResponse({'error': 'Invalid status'}, status=400)
        
        complaint.status = new_status
        if admin_response:
            complaint.admin_response = admin_response
        
        if new_status == 'resolved':
            complaint.resolved_at = timezone.now()
            complaint.admin = request.user
            
            # Create notification for the passenger
            notification = Notification.objects.create(
                notification_type='general',
                title=f'Complaint Resolved - {complaint.subject}',
                message=f'Your complaint "{complaint.subject}" has been resolved. {admin_response if admin_response else ""} Resolved by: {request.user.username} on {complaint.resolved_at.strftime("%Y-%m-%d %H:%M")}.',
                created_by=request.user,
                priority='medium'
            )
            
            NotificationRecipient.objects.create(
                notification=notification,
                recipient=complaint.passenger,
                delivery_method='app'
            )
        
        complaint.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Complaint status updated successfully',
            'new_status': new_status,
            'resolved_at': complaint.resolved_at.strftime('%Y-%m-%d %H:%M:%S') if complaint.resolved_at else None
        })
        
    except Complaint.DoesNotExist:
        return JsonResponse({'error': 'Complaint not found'}, status=404)
    except User.DoesNotExist:
        return JsonResponse({'error': 'Staff member not found'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

# Passenger Tickets
@login_required
def passenger_tickets(request):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    tickets = Ticket.objects.filter(passenger=request.user).order_by('-booked_at')
    
    # Calculate statistics
    total_tickets = tickets.count()
    active_tickets = tickets.filter(status='paid').count()
    used_tickets = tickets.filter(status='used').count()
    cancelled_tickets = tickets.filter(status='cancelled').count()
    
    context = {
        'tickets': tickets,
        'total_tickets': total_tickets,
        'active_tickets': active_tickets,
        'used_tickets': used_tickets,
        'cancelled_tickets': cancelled_tickets,
    }
    
    return render(request, 'transiteaseapp/passenger/tickets.html', context)

@login_required
def ticket_detail(request, ticket_id):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    ticket = get_object_or_404(Ticket, booking_id=ticket_id, passenger=request.user)
    return render(request, 'transiteaseapp/passenger/ticket_detail.html', {'ticket': ticket})

@login_required
def passenger_profile(request):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    from .forms import ProfileForm
    
    if request.method == 'POST':
        form = ProfileForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated successfully!')
            return redirect('passenger_profile')
    else:
        form = ProfileForm(instance=request.user)
    
    return render(request, 'transiteaseapp/passenger/profile.html', {
        'form': form,
        'user': request.user
    })

# Complaint Management
@login_required
def complaint_create(request):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        form = ComplaintForm(request.POST)
        if form.is_valid():
            complaint = form.save(commit=False)
            complaint.passenger = request.user
            
            # Auto-assign to available assistance staff or admin
            available_assistance = User.objects.filter(role='assistance', is_active=True).first()
            if available_assistance:
                complaint.assigned_to = available_assistance
            else:
                # If no assistance staff available, assign to admin
                available_admin = User.objects.filter(role='admin', is_active=True).first()
                if available_admin:
                    complaint.assigned_to = available_admin
            
            complaint.save()
            
            # Send notification (you can implement real-time notification here)
            messages.success(request, 'Complaint submitted successfully. We will respond within 24 hours.')
            return redirect('passenger_dashboard')
    else:
        # Fetch passenger's most recent ticket to auto-populate bus and route
        initial_data = {}
        recent_ticket = Ticket.objects.filter(
            passenger=request.user,
            status__in=['paid', 'booked']
        ).select_related('schedule__bus', 'route').order_by('-booked_at').first()
        
        if recent_ticket:
            if recent_ticket.schedule and recent_ticket.schedule.bus:
                initial_data['bus_number'] = recent_ticket.schedule.bus.bus_number
            if recent_ticket.route:
                initial_data['route_name'] = recent_ticket.route.name
        
        form = ComplaintForm(initial=initial_data)
    
    return render(request, 'transiteaseapp/complaint_form.html', {'form': form})

@login_required
def complaint_list(request):
    if request.user.role not in ['admin', 'assistance']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Get filter parameters
    status_filter = request.GET.get('status', '')
    priority_filter = request.GET.get('priority', '')
    search_query = request.GET.get('search', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    
    # Start with all complaints
    complaints = Complaint.objects.all().order_by('-created_at')
    template = 'transiteaseapp/admin/complaint_list.html'
    
    # Apply filters
    if status_filter and status_filter != 'all':
        complaints = complaints.filter(status=status_filter)
    
    if priority_filter and priority_filter != 'all':
        complaints = complaints.filter(priority=priority_filter)
    
    if search_query:
        complaints = complaints.filter(
            models.Q(passenger__username__icontains=search_query) |
            models.Q(passenger__first_name__icontains=search_query) |
            models.Q(passenger__last_name__icontains=search_query) |
            models.Q(subject__icontains=search_query) |
            models.Q(admin_response__icontains=search_query)
        )
    
    # Date range filtering
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, '%Y-%m-%d')
            complaints = complaints.filter(created_at__date__gte=date_from_obj.date())
        except ValueError:
            pass
    
    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, '%Y-%m-%d')
            complaints = complaints.filter(created_at__date__lte=date_to_obj.date())
        except ValueError:
            pass
    
    # Get staff members for reassignment (excluding current user)
    staff_members = User.objects.filter(
        role__in=['admin', 'assistance'], 
        is_active=True
    ).exclude(id=request.user.id)
    
    context = {
        'complaints': complaints,
        'staff_members': staff_members,
        'status_filter': status_filter,
        'priority_filter': priority_filter,
        'search_query': search_query,
        'date_from': date_from,
        'date_to': date_to,
    }
    
    return render(request, template, context)

# Delay Report (Driver)
@login_required
def delay_report_create(request):
    import logging
    logger = logging.getLogger(__name__)
    
    if request.user.role != 'driver':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        # Get delay time from form
        delay_minutes = request.POST.get('delay_minutes', '15')
        try:
            delay_minutes = int(delay_minutes)
            if delay_minutes < 1 or delay_minutes > 120:
                messages.error(request, 'Delay time must be between 1 and 120 minutes.')
                return render(request, 'transiteaseapp/driver/delay_report_form.html')
        except ValueError:
            messages.error(request, 'Please enter a valid delay time.')
            return render(request, 'transiteaseapp/driver/delay_report_form.html')
        
        # Get current schedule for this driver
        current_schedule = Schedule.objects.filter(
            assigned_driver=request.user,
            status__in=['scheduled', 'running']
        ).first()
        
        logger.info(f"Driver {request.user.username} reporting delay. Schedule found: {current_schedule is not None}")
        
        if current_schedule:
            # Create automatic delay report with user-entered delay time
            delay_report = DelayReport.objects.create(
                driver=request.user,
                schedule=current_schedule,
                delay_minutes=delay_minutes,
                reason=f'Running late - {delay_minutes} minutes delay reported',
                reported_at=timezone.now()
            )
            
            logger.info(f"Created delay report {delay_report.id} for schedule {current_schedule.id}")
            
            # Find affected passengers
            today = timezone.now().date()
            # Try to find tickets with the schedule first, then fallback to route and date
            affected_tickets = Ticket.objects.filter(
                journey_date=today,
                status__in=['booked', 'paid', 'expired']
            ).select_related('passenger', 'schedule', 'route')
            
            # Filter by schedule if available, otherwise by route
            if current_schedule:
                affected_tickets = affected_tickets.filter(
                    Q(schedule=current_schedule) | Q(route=current_schedule.route)
                )
            
            logger.info(f"Found {len(affected_tickets)} affected tickets for schedule {current_schedule.id} on {today}")
            for ticket in affected_tickets:
                logger.info(f"  - Passenger: {ticket.passenger.username}, Ticket: {ticket.booking_id}, Journey: {ticket.journey_date}, Schedule: {ticket.schedule}")
            
            # Create main notification
            notification = Notification.objects.create(
                notification_type='delay',
                title=f'Bus Delay Alert - {current_schedule.bus.bus_number}',
                message=f'Bus {current_schedule.bus.bus_number} on route {current_schedule.route.name} is delayed by {delay_minutes} minutes. Expected departure: {timezone.localtime(current_schedule.departure_time + timezone.timedelta(minutes=delay_minutes)).strftime("%H:%M")}. Original departure time: {timezone.localtime(current_schedule.departure_time).strftime("%H:%M")}. We apologize for the inconvenience.',
                related_schedule=current_schedule,
                related_bus=current_schedule.bus,
                related_delay_report=delay_report,
                created_by=request.user,
                priority='high' if delay_minutes > 30 else 'medium'
            )
            
            logger.info(f"Created notification {notification.notification_id} for delay report")
            
            # Get unique passengers from affected tickets to avoid duplicate notifications
            unique_passengers = affected_tickets.values_list('passenger', flat=True).distinct()
            
            # Add passenger recipients
            passenger_count = 0
            for passenger_id in unique_passengers:
                try:
                    passenger = User.objects.get(id=passenger_id)
                    # Create separate notification for each passenger
                    passenger_notification = Notification.objects.create(
                        notification_type='delay',
                        title=f'Bus Delay Alert - {current_schedule.bus.bus_number}',
                        message=f'Your bus {current_schedule.bus.bus_number} on route {current_schedule.route.name} is delayed by {delay_minutes} minutes. Expected departure: {timezone.localtime(current_schedule.departure_time + timezone.timedelta(minutes=delay_minutes)).strftime("%H:%M")}. Original departure time: {timezone.localtime(current_schedule.departure_time).strftime("%H:%M")}. We apologize for the inconvenience.',
                        related_schedule=current_schedule,
                        related_bus=current_schedule.bus,
                        related_delay_report=delay_report,
                        created_by=request.user,
                        priority='high' if delay_minutes > 30 else 'medium'
                    )
                    
                    NotificationRecipient.objects.create(
                        notification=passenger_notification,
                        recipient=passenger,
                        delivery_method='app'
                    )
                    passenger_count += 1
                    logger.info(f"  - Created notification {passenger_notification.notification_id} for passenger {passenger.username}")
                except User.DoesNotExist:
                    logger.warning(f"  - Passenger with ID {passenger_id} not found, skipping notification")
            
            # Create separate notification for admin users
            admin_users = User.objects.filter(role='admin')
            for admin in admin_users:
                # Create separate notification for each admin
                admin_notification = Notification.objects.create(
                    notification_type='delay',
                    title=f'Driver Delay Report - {current_schedule.bus.bus_number}',
                    message=f'Driver reported delay for bus {current_schedule.bus.bus_number} on route {current_schedule.route.name}. Delay: {delay_minutes} minutes. Affected passengers: {passenger_count}.',
                    related_schedule=current_schedule,
                    related_bus=current_schedule.bus,
                    related_delay_report=delay_report,
                    created_by=request.user,
                    priority='high' if delay_minutes > 30 else 'medium'
                )
                
                NotificationRecipient.objects.create(
                    notification=admin_notification,
                    recipient=admin,
                    delivery_method='app'
                )
                logger.info(f"  - Created notification {admin_notification.notification_id} for admin {admin.username}")
            
            # Add assistance staff recipients
            if current_schedule.assistance:
                NotificationRecipient.objects.create(
                    notification=notification,
                    recipient=current_schedule.assistance,
                    delivery_method='app'
                )
                logger.info(f"  - Created notification recipient for assistance {current_schedule.assistance.username}")
            
            # Update delay report with notification stats
            delay_report.notification_sent = True
            delay_report.passengers_notified = passenger_count
            delay_report.save()
            
            logger.info(f"Delay report processing complete. Notified {passenger_count} passengers.")
            
            # Update schedule status to show delay
            current_schedule.status = 'running'  # Keep as running but delay is reported
            
            # Create admin notification (as a complaint for tracking)
            try:
                admin_notification = Complaint.objects.create(
                    passenger=request.user,  # Driver as reporter
                    subject=f'Delay Report - Bus {current_schedule.bus.bus_number} ({passenger_count} passengers notified)',
                    description=f'Driver {request.user.username} has reported a delay for bus {current_schedule.bus.bus_number} on route {current_schedule.route.name}. Delay: {delay_minutes} minutes. Reason: Running late - {delay_minutes} minutes delay reported. {passenger_count} passengers have been automatically notified via app notifications. Schedule departure time: {current_schedule.departure_time.strftime("%H:%M")}. Assistance staff: {current_schedule.assistance.username if current_schedule.assistance else "Not assigned"}.',
                    priority='high' if delay_minutes > 30 else 'medium',
                    status='pending',
                    bus_number=current_schedule.bus.bus_number,
                    route_name=current_schedule.route.name,
                    incident_time=timezone.now(),
                    created_at=timezone.now()
                )
                
                # Get admin users to assign the notification
                admin_users = User.objects.filter(role='admin').first()
                if admin_users:
                    admin_notification.assigned_to = admin_users
                    admin_notification.save()
                    
            except:
                pass  # If complaint creation fails, continue with other operations
            
            messages.success(
                request, 
                f'Delay notification sent successfully! '
                f'Notified {passenger_count} passengers, admin, and assistance staff. '
                f'Delay: {delay_minutes} minutes.'
            )
        else:
            messages.error(request, 'No active schedule found to report delay for.')
        
        return redirect('driver_dashboard')
    
    return render(request, 'transiteaseapp/driver/delay_report_form.html')

# Bus Search (Passenger)
@login_required
def bus_search(request):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    routes = Route.objects.filter(status='active').prefetch_related('stops')
    
    # Advanced search functionality
    from_query = request.GET.get('from', '')
    to_query = request.GET.get('to', '')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '')
    selected_date = request.GET.get('date', '')
    
    # Parse selected date or use today
    if selected_date:
        try:
            from datetime import datetime
            search_date = datetime.strptime(selected_date, '%Y-%m-%d').date()
        except ValueError:
            search_date = timezone.now().date()
    else:
        search_date = timezone.now().date()
    
    # Apply search filters
    if from_query:
        routes = routes.filter(
            models.Q(start_point__icontains=from_query) |
            models.Q(stops__name__icontains=from_query)
        ).distinct()
    
    if to_query:
        routes = routes.filter(
            models.Q(end_point__icontains=to_query) |
            models.Q(stops__name__icontains=to_query)
        ).distinct()
    
    if search_query:
        routes = routes.filter(
            models.Q(name__icontains=search_query) |
            models.Q(start_point__icontains=search_query) |
            models.Q(end_point__icontains=search_query) |
            models.Q(stops__name__icontains=search_query)
        ).distinct()
    
    # Apply sorting
    if sort_by == 'price':
        routes = routes.order_by('base_fare')
    elif sort_by == 'duration':
        routes = routes.order_by('estimated_time')
    elif sort_by == 'popular':
        routes = routes.order_by('-id')  # Placeholder for popularity logic
    else:
        routes = routes.order_by('name')
    
    # Add mock data for enhanced display
    for route in routes:
        # Attach a live bus id (if available) for tracking links
        running_schedule = Schedule.objects.filter(
            route=route,
            departure_time__date=search_date,
            status='running'
        ).select_related('bus').order_by('departure_time').first()
        fallback_schedule = None
        if not running_schedule:
            fallback_schedule = Schedule.objects.filter(
                route=route,
                departure_time__date=search_date,
                status='scheduled'
            ).select_related('bus').order_by('departure_time').first()
        chosen = running_schedule or fallback_schedule
        route.live_bus_id = chosen.bus.id if chosen and chosen.bus else None
        
        # Add journey date and time information
        if chosen:
            route.journey_date = chosen.departure_time.date()
            route.journey_time = chosen.departure_time.time()
        else:
            route.journey_date = search_date
            route.journey_time = None
        
        # Check if journey is completed for selected date (departure time has passed)
        completed_schedule = Schedule.objects.filter(
            route=route,
            departure_time__date=search_date,
            departure_time__lt=timezone.now()  # Departure time has passed
        ).exists()
        route.journey_completed = completed_schedule
        
        # Add mock data for estimated_time and distance if not present
        if not hasattr(route, 'estimated_time') or route.estimated_time is None:
            route.estimated_time = f"{30 + route.id % 60}"  # Mock time between 30-90 minutes
        if not hasattr(route, 'distance') or route.distance is None:
            route.distance = f"{10 + route.id % 40}"  # Mock distance between 10-50 km
    
    context = {
        'routes': routes, 
        'search_query': search_query or from_query or to_query,
        'today': timezone.now().date(),
        'selected_date': search_date
    }
    
    return render(request, 'transiteaseapp/passenger/bus_search.html', context)

# Convenience fee constant
CONVENIENCE_FEE = 5.00

# Booking Flow (Passenger)
@login_required
def book_ticket(request, route_id):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    route = get_object_or_404(Route, id=route_id, status='active')
    stops = route.stops.all().order_by('stop_order')
    ticket_types = TicketType.objects.filter(is_active=True)
    
    # Get today's schedules for this route, filtering out past times
    from datetime import datetime
    from django.utils import timezone
    now = timezone.now()
    schedules = Schedule.objects.filter(
        route=route,
        departure_time__gte=now,
        status__in=['scheduled', 'running']
    ).order_by('departure_time')
    
    if request.method == 'POST':
        from_stop_id = request.POST.get('from_stop')
        to_stop_id = request.POST.get('to_stop')
        ticket_type_id = request.POST.get('ticket_type')
        journey_date = request.POST.get('journey_date')
        schedule_id = request.POST.get('schedule')
        
        # Validation - check each field individually for better error handling
        validation_errors = []
        
        if not from_stop_id or from_stop_id.strip() == '':
            validation_errors.append('boarding stop')
        
        if not to_stop_id or to_stop_id.strip() == '':
            validation_errors.append('destination stop')
            
        if not ticket_type_id or ticket_type_id.strip() == '':
            validation_errors.append('ticket type')
            
        if not journey_date or journey_date.strip() == '':
            validation_errors.append('journey date')
        
        # Debug logging for form data
        print(f"DEBUG - Form data received:")
        print(f"from_stop_id: '{from_stop_id}' (type: {type(from_stop_id)})")
        print(f"to_stop_id: '{to_stop_id}' (type: {type(to_stop_id)})")
        print(f"ticket_type_id: '{ticket_type_id}' (type: {type(ticket_type_id)})")
        print(f"journey_date: '{journey_date}' (type: {type(journey_date)})")
        print(f"schedule_id: '{schedule_id}' (type: {type(schedule_id)})")
        print(f"POST data keys: {list(request.POST.keys())}")
        print(f"Full POST data: {dict(request.POST)}")
        
        # Additional validation checks
        print(f"DEBUG - Validation checks:")
        print(f"  from_stop_id is None: {from_stop_id is None}")
        print(f"  from_stop_id empty string: {from_stop_id == ''}")
        print(f"  from_stop_id after strip: '{from_stop_id.strip() if from_stop_id else 'None'}'")
        print(f"  to_stop_id is None: {to_stop_id is None}")
        print(f"  to_stop_id empty string: {to_stop_id == ''}")
        print(f"  to_stop_id after strip: '{to_stop_id.strip() if to_stop_id else 'None'}'")
        
        if validation_errors:
            print(f"DEBUG - Validation failed: missing {', '.join(validation_errors)}")
            messages.error(request, f'Please fill the following required fields: {", ".join(validation_errors)}.')
        else:
            print("DEBUG - Validation passed, proceeding with booking")
            from_stop = get_object_or_404(Stop, id=from_stop_id, route=route)
            to_stop = get_object_or_404(Stop, id=to_stop_id, route=route)
            ticket_type = get_object_or_404(TicketType, id=ticket_type_id)
            
            # Handle optional schedule selection
            schedule = None
            if schedule_id:
                try:
                    schedule = Schedule.objects.get(id=schedule_id)
                    # Validate that schedule is not in the past
                    if schedule.departure_time < timezone.now():
                        messages.error(request, 'Cannot book a bus that has already departed. Please select a future schedule.')
                        return redirect('book_ticket', route_id=route.id)
                except Schedule.DoesNotExist:
                    messages.warning(request, 'Selected schedule not found. Using default pricing.')
                    schedule = None
            
            # Calculate dynamic price based on bus stop pricing
            base_price = 0.0
            if schedule and schedule.bus:
                # Try to get bus-specific pricing
                bus_pricing = BusStopPricing.objects.filter(
                    bus=schedule.bus,
                    from_stop=from_stop,
                    to_stop=to_stop,
                    is_active=True
                ).first()
                
                if bus_pricing:
                    base_price = bus_pricing.price
                else:
                    # Fallback to route base fare with distance calculation
                    # Calculate distance factor based on stop positions
                    distance_factor = abs(to_stop.stop_order - from_stop.stop_order) / len(stops)
                    route_base_price = float(route.base_fare)
                    
                    # Apply fare type multiplier
                    fare_multipliers = {
                        'standard': 1.0,
                        'premium': 1.5,
                        'economy': 0.8
                    }
                    multiplier = fare_multipliers.get(schedule.bus.fare_type, 1.0)
                    
                    base_price = route_base_price * distance_factor * multiplier
            else:
                # No schedule selected, use ticket type price
                base_price = ticket_type.price
            
            # Add convenience fee to get final price
            price = base_price + CONVENIENCE_FEE
            
            # Create ticket
            ticket = Ticket.objects.create(
                passenger=request.user,
                ticket_type=ticket_type,
                route=route,
                schedule=schedule,
                from_stop=from_stop,
                to_stop=to_stop,
                journey_date=journey_date,
                price=price,
                status='booked'
            )
            
            return redirect('payment_process', ticket_id=ticket.booking_id)
    
    return render(request, 'transiteaseapp/passenger/book_ticket.html', {
        'route': route,
        'stops': stops,
        'ticket_types': ticket_types,
        'schedules': schedules,
    })

# Admin Pricing Management
@login_required
def manage_pricing(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    buses = Bus.objects.filter(status='active').order_by('bus_number')
    
    context = {
        'buses': buses,
    }
    return render(request, 'transiteaseapp/admin/manage_pricing.html', context)

@login_required
def get_bus_pricing(request, bus_id):
    """API endpoint to get pricing for a specific bus"""
    if request.user.role != 'admin':
        return JsonResponse({'error': 'Unauthorized'}, status=403)
    
    try:
        bus = get_object_or_404(Bus, id=bus_id)
        pricing = BusStopPricing.objects.filter(bus=bus).select_related('from_stop', 'to_stop')
        
        pricing_data = []
        for price in pricing:
            pricing_data.append({
                'id': price.id,
                'from_stop': {
                    'id': price.from_stop.id,
                    'name': price.from_stop.name,
                    'stop_order': price.from_stop.stop_order
                },
                'to_stop': {
                    'id': price.to_stop.id,
                    'name': price.to_stop.name,
                    'stop_order': price.to_stop.stop_order
                },
                'price': float(price.price),
                'distance_km': price.distance_km,
                'is_active': price.is_active
            })
        
        return JsonResponse({
            'success': True,
            'bus': {
                'id': bus.id,
                'bus_number': bus.bus_number,
                'license_plate': bus.license_plate,
                'fare_type': bus.fare_type
            },
            'pricing': pricing_data
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def save_bus_pricing(request):
    """API endpoint to save/update bus pricing"""
    if request.user.role != 'admin':
        return JsonResponse({'error': 'Unauthorized'}, status=403)
    
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    try:
        data = json.loads(request.body)
        bus_id = data.get('bus_id')
        from_stop_id = data.get('from_stop')
        to_stop_id = data.get('to_stop')
        price = data.get('price')
        distance_km = data.get('distance_km')
        pricing_id = data.get('pricing_id')  # For updates
        
        bus = get_object_or_404(Bus, id=bus_id)
        from_stop = get_object_or_404(Stop, id=from_stop_id)
        to_stop = get_object_or_404(Stop, id=to_stop_id)
        
        if pricing_id:
            # Update existing pricing
            pricing = get_object_or_404(BusStopPricing, id=pricing_id, bus=bus)
            pricing.from_stop = from_stop
            pricing.to_stop = to_stop
            pricing.price = price
            pricing.distance_km = distance_km
            pricing.save()
        else:
            # Create new pricing
            pricing, created = BusStopPricing.objects.get_or_create(
                bus=bus,
                from_stop=from_stop,
                to_stop=to_stop,
                defaults={
                    'price': price,
                    'distance_km': distance_km,
                    'route': from_stop.route
                }
            )
            
            if not created:
                pricing.price = price
                pricing.distance_km = distance_km
                pricing.save()
        
        return JsonResponse({
            'success': True,
            'pricing': {
                'id': pricing.id,
                'from_stop': pricing.from_stop.name,
                'to_stop': pricing.to_stop.name,
                'price': float(pricing.price),
                'distance_km': pricing.distance_km,
                'is_active': pricing.is_active
            }
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def delete_bus_pricing(request, pricing_id):
    """API endpoint to delete bus pricing"""
    if request.user.role != 'admin':
        return JsonResponse({'error': 'Unauthorized'}, status=403)
    
    if request.method != 'DELETE':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    try:
        pricing = get_object_or_404(BusStopPricing, id=pricing_id)
        pricing.delete()
        
        return JsonResponse({'success': True})
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def generate_bulk_pricing(request):
    """API endpoint to generate bulk pricing for a bus"""
    if request.user.role != 'admin':
        return JsonResponse({'error': 'Unauthorized'}, status=403)
    
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    try:
        data = json.loads(request.body)
        bus_id = data.get('bus_id')
        base_price_per_km = data.get('base_price_per_km', 5.0)
        multiplier = data.get('multiplier', 1.0)
        
        bus = get_object_or_404(Bus, id=bus_id)
        
        # Get all routes for this bus
        routes = Route.objects.filter(
            schedule__bus=bus,
            schedule__status__in=['scheduled', 'running']
        ).distinct()
        
        created_pricing = []
        
        for route in routes:
            stops = list(route.stops.all().order_by('stop_order'))
            
            # Generate pricing for all stop combinations
            for i in range(len(stops)):
                for j in range(i + 1, len(stops)):
                    from_stop = stops[i]
                    to_stop = stops[j]
                    
                    # Calculate distance (simplified - in real implementation would use actual coordinates)
                    distance_factor = (j - i) / len(stops)
                    distance_km = route.distance * distance_factor
                    
                    # Calculate price
                    price = base_price_per_km * distance_km * multiplier
                    
                    # Create or update pricing
                    pricing, created = BusStopPricing.objects.get_or_create(
                        bus=bus,
                        from_stop=from_stop,
                        to_stop=to_stop,
                        defaults={
                            'price': price,
                            'distance_km': distance_km,
                            'route': route,
                            'is_active': True
                        }
                    )
                    
                    if not created:
                        pricing.price = price
                        pricing.distance_km = distance_km
                        pricing.save()
                    
                    created_pricing.append({
                        'from_stop': from_stop.name,
                        'to_stop': to_stop.name,
                        'price': float(price),
                        'distance_km': distance_km
                    })
        
        return JsonResponse({
            'success': True,
            'message': f'Generated {len(created_pricing)} pricing entries',
            'pricing': created_pricing
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

# API endpoint to get pricing for stop combinations
@login_required
def get_stop_pricing(request):
    """API endpoint to get pricing for specific stop combinations"""
    if request.user.role != 'passenger':
        return JsonResponse({'error': 'Unauthorized'}, status=403)
    
    from_stop_id = request.GET.get('from_stop')
    to_stop_id = request.GET.get('to_stop')
    schedule_id = request.GET.get('schedule')
    
    if not all([from_stop_id, to_stop_id]):
        return JsonResponse({'error': 'Missing stop information'}, status=400)
    
    try:
        from_stop = get_object_or_404(Stop, id=from_stop_id)
        to_stop = get_object_or_404(Stop, id=to_stop_id)
        
        price = 0.0
        distance_km = 0.0
        
        if schedule_id:
            schedule = get_object_or_404(Schedule, id=schedule_id)
            
            # Try to get bus-specific pricing
            bus_pricing = BusStopPricing.objects.filter(
                bus=schedule.bus,
                from_stop=from_stop,
                to_stop=to_stop,
                is_active=True
            ).first()
            
            if bus_pricing:
                price = float(bus_pricing.price)
                distance_km = bus_pricing.distance_km
            else:
                # Calculate fallback pricing
                route = from_stop.route
                stops = route.stops.all().order_by('stop_order')
                distance_factor = abs(to_stop.stop_order - from_stop.stop_order) / len(stops)
                base_price = float(route.base_fare)
                
                fare_multipliers = {
                    'standard': 1.0,
                    'premium': 1.5,
                    'economy': 0.8
                }
                multiplier = fare_multipliers.get(schedule.bus.fare_type, 1.0)
                
                price = base_price * distance_factor * multiplier
                distance_km = route.distance * distance_factor
        else:
            # No schedule, return route base pricing
            route = from_stop.route
            stops = route.stops.all().order_by('stop_order')
            distance_factor = abs(to_stop.stop_order - from_stop.stop_order) / len(stops)
            price = float(route.base_fare) * distance_factor
            distance_km = route.distance * distance_factor
        
        return JsonResponse({
            'price': price,
            'distance_km': distance_km,
            'from_stop': from_stop.name,
            'to_stop': to_stop.name
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def select_seats(request, ticket_id):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    ticket = get_object_or_404(Ticket, booking_id=ticket_id, passenger=request.user)
    
    if ticket.status != 'booked':
        messages.error(request, 'This ticket cannot be modified.')
        return redirect('passenger_tickets')
    
    if request.method == 'POST':
        # For now, we'll just proceed to payment (seat selection can be added later)
        return redirect('payment_process', ticket_id=ticket.booking_id)
    
    return render(request, 'transiteaseapp/passenger/select_seats.html', {'ticket': ticket})

@login_required
def payment_process(request, ticket_id):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    ticket = get_object_or_404(Ticket, booking_id=ticket_id, passenger=request.user)
    
    if ticket.status != 'booked':
        messages.error(request, 'This ticket cannot be paid for.')
        return redirect('passenger_tickets')
    
    if request.method == 'POST':
        payment_method = request.POST.get('payment_method', 'razorpay')
        
        # Create payment record based on method
        payment_details = {}
        transaction_id = f"TXN{int(time.time())}{random.randint(1000, 9999)}"
        
        if payment_method == 'upi':
            upi_id = request.POST.get('upi_id', '')
            payment_details = {
                'upi_id': upi_id,
                'payment_app': 'UPI'
            }
        elif payment_method == 'card':
            card_number = request.POST.get('card_number', '')
            expiry = request.POST.get('expiry', '')
            cardholder_name = request.POST.get('cardholder_name', '')
            # Mask card number for security
            masked_card = f"xxxx-xxxx-xxxx-{card_number[-4:]}" if len(card_number) >= 4 else "xxxx"
            payment_details = {
                'card_number': masked_card,
                'expiry': expiry,
                'cardholder_name': cardholder_name,
                'card_type': 'Credit/Debit'
            }
        elif payment_method == 'netbanking':
            bank = request.POST.get('bank', '')
            bank_names = {
                'sbi': 'State Bank of India',
                'hdfc': 'HDFC Bank',
                'icici': 'ICICI Bank',
                'axis': 'Axis Bank',
                'pnb': 'Punjab National Bank',
                'bob': 'Bank of Baroda',
                'canara': 'Canara Bank',
                'union': 'Union Bank of India'
            }
            payment_details = {
                'bank_name': bank_names.get(bank, bank),
                'bank_code': bank
            }
        elif payment_method == 'gpay':
            payment_details = {
                'payment_app': 'Google Pay',
                'payment_type': 'QR Code'
            }
        
        # Create payment record
        payment = Payment.objects.create(
            ticket=ticket,
            payment_method=payment_method,
            amount=ticket.price,
            status='completed',
            transaction_id=transaction_id,
            payment_details=payment_details
        )
        
        # Update ticket status and generate QR code
        ticket.status = 'paid'
        from transiteaseapp.utils import generate_qr_code
        ticket.qr_code = generate_qr_code(ticket)
        ticket.save()
        
        # Success message based on payment method
        method_names = {
            'gpay': 'Google Pay',
            'upi': 'UPI',
            'card': 'Card',
            'netbanking': 'Net Banking',
            'razorpay': 'Razorpay'
        }
        
        messages.success(request, f'Payment successful via {method_names.get(payment_method, "Payment")}! Your ticket is now active.')
        return redirect('confirm_booking', ticket_id=ticket.booking_id)
    
    # GET request - show payment page
    return render(request, 'transiteaseapp/passenger/payment.html', {
        'ticket': ticket,
        'fallback_mode': True,  # Always use our new payment methods
        'razorpay_available': False,
        'amount': int(ticket.price * 100)  # For template compatibility
    })

@login_required
def confirm_booking(request, ticket_id):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    ticket = get_object_or_404(Ticket, booking_id=ticket_id, passenger=request.user)
    return render(request, 'transiteaseapp/passenger/confirm_booking.html', {'ticket': ticket})

# QR Code Verification (for conductors/drivers/assistance)
@login_required
def verify_ticket_qr(request):
    if request.user.role not in ['driver', 'assistance', 'admin']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        qr_data = request.POST.get('qr_data', '')
        if qr_data:
            from transiteaseapp.utils import verify_qr_code
            booking_id, error = verify_qr_code(qr_data)
            
            if error:
                messages.error(request, error)
                return redirect('verify_ticket_qr')
            
            try:
                ticket = Ticket.objects.get(booking_id=booking_id)
                return render(request, 'transiteaseapp/verify/ticket_result.html', {
                    'ticket': ticket,
                    'verification_success': True
                })
            except Ticket.DoesNotExist:
                messages.error(request, 'Ticket not found')
                return redirect('verify_ticket_qr')
        else:
            messages.error(request, 'Please provide QR code data')
    
    return render(request, 'transiteaseapp/verify/scan_qr.html')

@login_required
def manual_ticket_verify(request):
    if request.user.role not in ['driver', 'assistance', 'admin']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        booking_id = request.POST.get('booking_id', '')
        if booking_id:
            try:
                ticket = Ticket.objects.get(booking_id=booking_id)
                # Mark ticket as verified
                ticket.verified_at = timezone.now()
                ticket.verified_by = request.user
                ticket.save()
                return render(request, 'transiteaseapp/verify/ticket_result.html', {
                    'ticket': ticket,
                    'verification_success': True
                })
            except Ticket.DoesNotExist:
                messages.error(request, 'Ticket not found')
                return redirect('manual_ticket_verify')
        else:
            messages.error(request, 'Please provide booking ID')
    
    return render(request, 'transiteaseapp/verify/manual_verify.html')

# API endpoint for bus listing
@login_required
def api_buses(request):
    """API endpoint to get list of buses for manual tracking simulation"""
    if request.user.role != 'passenger':
        return JsonResponse({'error': 'Access denied'}, status=403)
    
    buses = Bus.objects.select_related('route').all()
    
    buses_data = []
    for bus in buses:
        buses_data.append({
            'id': bus.id,
            'bus_number': bus.bus_number,
            'route_name': bus.route.name if bus.route else 'No Route',
            'driver_name': bus.driver.get_full_name() if bus.driver else 'No Driver',
            'capacity': bus.capacity
        })
    
    return JsonResponse({'buses': buses_data})

# API endpoint for manual tracking simulation data
@login_required
def api_manual_tracking_simulation(request, bus_id):
    """API endpoint to get manual tracking simulation data"""
    if request.user.role != 'passenger':
        return JsonResponse({'error': 'Access denied'}, status=403)
    
    try:
        bus = Bus.objects.get(id=bus_id)
        
        # Get today's trip state for this bus
        today = timezone.now().date()
        trip_state = TripState.objects.filter(
            bus=bus,
            created_at__date=today
        ).first()
        
        # Get current schedule to access route information
        current_schedule = Schedule.objects.filter(
            bus=bus,
            departure_time__date=today
        ).first()
        
        # Create simulation data based on trip state or defaults
        if trip_state:
            simulation_data = {
                'success': True,
                'bus_number': bus.bus_number,
                'route_name': current_schedule.route.name if current_schedule and current_schedule.route else 'No Route',
                'driver_name': trip_state.driver.get_full_name() if trip_state.driver else 'No Driver',
                'capacity': bus.capacity,
                'current_stop': trip_state.current_stop.name if trip_state.current_stop else 'Not Started',
                'next_stop': trip_state.next_stop.name if trip_state.next_stop else 'End of Route',
                'trip_status': trip_state.get_trip_status_display(),
                'passengers_count': trip_state.passengers_count,
                'progress_percentage': round(trip_state.progress_percentage, 1),
                'current_stop_index': trip_state.stop_index,
                'stops': []
            }
            
            # Add stops from route
            if current_schedule and current_schedule.route and current_schedule.route.stops.exists():
                stops = current_schedule.route.stops.order_by('stop_order')
                simulation_data['stops'] = [
                    {
                        'name': stop.name,
                        'time': stop.arrival_time_offset
                    }
                    for stop in stops
                ]
        else:
            # Default simulation stops
            simulation_data['stops'] = [
                {'name': 'Start Terminal', 'time': 0},
                {'name': 'Main Street', 'time': 10},
                {'name': 'City Center', 'time': 20},
                {'name': 'Airport', 'time': 30}
            ]
            
    except Bus.DoesNotExist:
        return JsonResponse({'error': 'Bus not found'}, status=404)
    
    return JsonResponse(simulation_data)

# API endpoint for unread notifications count
@login_required
def api_unread_notifications(request):
    if request.user.role not in ['admin', 'assistance']:
        return JsonResponse({'error': 'Access denied'}, status=403)
    
    unread_notifications = Notification.objects.filter(read=False).count()
    return JsonResponse({'unread_notifications': unread_notifications})

@login_required
def admin_feedback_list(request):
    if request.user.role not in ['admin', 'assistance']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Get filter parameters
    status_filter = request.GET.get('status', 'all')
    rating_filter = request.GET.get('rating', 'all')
    priority_filter = request.GET.get('priority', 'all')
    search_query = request.GET.get('search', '')
    
    # Start with all feedback
    feedback_list = Feedback.objects.all().select_related('user', 'ticket', 'responded_by')
    
    # Apply filters
    if status_filter != 'all':
        feedback_list = feedback_list.filter(status=status_filter)
    
    if rating_filter != 'all':
        feedback_list = feedback_list.filter(rating=rating_filter)
    
    if priority_filter != 'all':
        feedback_list = feedback_list.filter(priority=priority_filter)
    
    if search_query:
        feedback_list = feedback_list.filter(
            models.Q(user__username__icontains=search_query) |
            models.Q(user__first_name__icontains=search_query) |
            models.Q(user__last_name__icontains=search_query) |
            models.Q(comments__icontains=search_query) |
            models.Q(admin_response__icontains=search_query)
        )
    
    # Order by most recent first, with priority feedback first
    priority_order = Case(
        When(priority='urgent', then=0),
        When(priority='high', then=1),
        When(priority='medium', then=2),
        When(priority='low', then=3),
        default=4,
        output_field=models.IntegerField(),
    )
    feedback_list = feedback_list.annotate(
        priority_order=priority_order
    ).order_by('priority_order', '-created_at')
    
    # Pagination
    paginator = Paginator(feedback_list, 20)
    page = request.GET.get('page')
    feedbacks = paginator.get_page(page)
    
    # Statistics
    total_feedback = Feedback.objects.count()
    new_feedback = Feedback.objects.filter(status='new').count()
    avg_rating = Feedback.objects.aggregate(avg_rating=models.Avg('rating'))['avg_rating'] or 0
    
    context = {
        'feedbacks': feedbacks,
        'total_feedback': total_feedback,
        'new_feedback': new_feedback,
        'avg_rating': round(avg_rating, 1),
        'status_filter': status_filter,
        'rating_filter': rating_filter,
        'priority_filter': priority_filter,
        'search_query': search_query,
    }
    
    return render(request, 'transiteaseapp/admin/feedback_list.html', context)

@login_required
def admin_feedback_detail(request, feedback_id):
    if request.user.role not in ['admin', 'assistance']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    feedback = get_object_or_404(Feedback, feedback_id=feedback_id)
    
    # Update status to 'reviewed' if it's 'new'
    if feedback.status == 'new':
        feedback.status = 'reviewed'
        feedback.save()
    
    context = {
        'feedback': feedback,
    }
    
    return render(request, 'transiteaseapp/admin/feedback_detail.html', context)

@login_required
def admin_feedback_respond(request, feedback_id):
    if request.user.role not in ['admin', 'assistance']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    feedback = get_object_or_404(Feedback, feedback_id=feedback_id)
    
    if request.method == 'POST':
        response_text = request.POST.get('admin_response')
        new_status = request.POST.get('status')
        
        if response_text:
            feedback.admin_response = response_text
            feedback.responded_at = timezone.now()
            feedback.responded_by = request.user
            feedback.status = new_status or 'responded'
            feedback.save()
            
            messages.success(request, 'Response submitted successfully!')
            return redirect('admin_feedback_detail', feedback_id=feedback_id)
        else:
            messages.error(request, 'Please provide a response.')
    
    context = {
        'feedback': feedback,
    }
    
    return render(request, 'transiteaseapp/admin/feedback_respond.html', context)

# Feedback (Passenger & Driver)
@login_required
def feedback_create(request):
    if request.user.role not in ['passenger', 'driver']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        form = FeedbackForm(request.POST)
        if form.is_valid():
            feedback = form.save(commit=False)
            # Set the user who submitted the feedback
            feedback.user = request.user
            
            # Auto-set priority based on rating
            if feedback.rating <= 2:
                feedback.priority = 'high'
            elif feedback.rating == 3:
                feedback.priority = 'medium'
            else:
                feedback.priority = 'low'
            
            feedback.save()
            
            # Get rating text for personalized message
            rating_texts = {
                1: "1-star",
                2: "2-star", 
                3: "3-star",
                4: "4-star",
                5: "5-star"
            }
            rating_text = rating_texts.get(feedback.rating, "rating")
            
            # Create role-appropriate success message
            if request.user.role == 'passenger':
                success_message = f'🎉 Thank you for your {rating_text} feedback! Your insights help us improve TransitEase for everyone. We appreciate you taking the time to share your experience!'
                redirect_url = 'passenger_dashboard'
            elif request.user.role == 'driver':
                success_message = f'🎉 Thank you for your {rating_text} feedback! Your professional insights help us improve our services and driver experience. We appreciate you taking the time to share your experience!'
                redirect_url = 'driver_dashboard'
            else:
                success_message = f'🎉 Thank you for your {rating_text} feedback! Your insights help us improve TransitEase for everyone.'
                redirect_url = 'dashboard'
            
            # Check if this is an AJAX request
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': True,
                    'message': success_message,
                    'feedback_id': str(feedback.feedback_id),
                    'rating': feedback.rating
                })
            
            # Regular form submission
            messages.success(request, success_message)
            return redirect(redirect_url)
    else:
        form = FeedbackForm()
    
    return render(request, 'transiteaseapp/feedback_form.html', {'form': form})

@login_required
def contact_admin(request):
    if request.user.role not in ['driver', 'assistance']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    if request.method == 'POST':
        subject = request.POST.get('subject')
        message = request.POST.get('message')
        urgency_level = request.POST.get('urgency_level')
        request_type = request.POST.get('request_type')
        
        if subject and message:
            urgent_request = UrgentRequest.objects.create(
                user=request.user,
                subject=subject,
                message=message,
                urgency_level=urgency_level,
                request_type=request_type
            )
            
            # Notify admins (in real implementation, this would send notifications)
            messages.success(request, 'Your urgent request has been sent to administrators.')
            return redirect('contact_admin')
        else:
            messages.error(request, 'Please fill in all required fields.')
    
    # Get user's request history
    user_requests = UrgentRequest.objects.filter(user=request.user).order_by('-created_at')[:10]
    
    context = {
        'user_requests': user_requests,
    }
    
    return render(request, 'transiteaseapp/common/contact_admin.html', context)

from django.http import JsonResponse
from django.contrib.auth.decorators import login_required

# API endpoint for unread notifications count
@login_required
def unread_notifications_count(request):
    """API endpoint to get unread notifications count"""
    if request.user.role not in ['passenger', 'driver', 'admin', 'assistance']:
        return JsonResponse({'error': 'Access denied'}, status=403)
    
    unread_count = NotificationRecipient.objects.filter(
        recipient=request.user,
        status='sent'
    ).count()
    
    latest_notification = NotificationRecipient.objects.filter(
        recipient=request.user,
        status='sent'
    ).select_related('notification').order_by('-sent_at').first()
    
    return JsonResponse({
        'unread_count': unread_count,
        'latest_notification': {
            'title': latest_notification.notification.title if latest_notification else None,
            'message': latest_notification.notification.message[:100] + '...' if latest_notification and len(latest_notification.notification.message) > 100 else latest_notification.notification.message if latest_notification else None
        }
    })

# Notification Views
@login_required
def passenger_notifications(request):
    if request.user.role != 'passenger':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Get all notifications for this passenger
    notifications = NotificationRecipient.objects.filter(
        recipient=request.user
    ).select_related('notification', 'notification__related_schedule', 'notification__related_bus').order_by('-sent_at')
    
    # Mark notifications as read if requested
    if request.method == 'POST' and 'mark_read' in request.POST:
        notification_id = request.POST.get('notification_id')
        try:
            notification_recipient = NotificationRecipient.objects.get(
                notification_id=notification_id,
                recipient=request.user
            )
            if notification_recipient.status != 'read':
                notification_recipient.status = 'read'
                notification_recipient.read_at = timezone.now()
                notification_recipient.save()
                messages.success(request, 'Notification marked as read.')
        except NotificationRecipient.DoesNotExist:
            messages.error(request, 'Notification not found.')
        return redirect('passenger_notifications')
    
    # Get unread count
    unread_count = notifications.filter(status='sent').count()
    
    context = {
        'notifications': notifications,
        'unread_count': unread_count,
    }
    
    return render(request, 'transiteaseapp/passenger/notifications.html', context)

@login_required
def admin_notifications(request):
    if request.user.role not in ['admin', 'assistance']:
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Get all notifications for admin/assistance staff
    notifications = NotificationRecipient.objects.filter(
        recipient=request.user
    ).select_related('notification', 'notification__related_schedule', 'notification__related_bus', 'notification__created_by').order_by('-sent_at')
    
    # Filter by notification type if specified
    notification_type = request.GET.get('type', '')
    if notification_type:
        notifications = notifications.filter(notification__notification_type=notification_type)
    
    # Get statistics
    total_notifications = notifications.count()
    unread_notifications = notifications.filter(status='sent').count()
    delay_notifications = notifications.filter(notification__notification_type='delay').count()
    
    context = {
        'notifications': notifications,
        'total_notifications': total_notifications,
        'unread_notifications': unread_notifications,
        'delay_notifications': delay_notifications,
        'current_type': notification_type,
    }
    
    return render(request, 'transiteaseapp/admin/notifications.html', context)

@login_required
def mark_notification_read(request, notification_id):
    """Mark a specific notification as read"""
    try:
        notification_recipient = NotificationRecipient.objects.get(
            notification_id=notification_id,
            recipient=request.user
        )
        if notification_recipient.status != 'read':
            notification_recipient.status = 'read'
            notification_recipient.read_at = timezone.now()
            notification_recipient.save()
        
        # Return JSON response for AJAX requests
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'status': 'success', 'message': 'Notification marked as read'})
        
        messages.success(request, 'Notification marked as read.')
        
    except NotificationRecipient.DoesNotExist:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'status': 'error', 'message': 'Notification not found'})
        messages.error(request, 'Notification not found.')
    
    # Redirect based on user role
    if request.user.role == 'passenger':
        return redirect('passenger_notifications')
    else:
        return redirect('admin_notifications')

@login_required
def mark_all_notifications_read(request):
    """Mark all notifications as read for the current user"""
    try:
        updated_count = NotificationRecipient.objects.filter(
            recipient=request.user,
            status='sent'
        ).update(
            status='read',
            read_at=timezone.now()
        )
        
        # Return JSON response for AJAX requests
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'status': 'success', 
                'message': f'{updated_count} notifications marked as read'
            })
        
        messages.success(request, f'{updated_count} notifications marked as read.')
        
    except Exception as e:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'status': 'error', 'message': 'Failed to mark notifications as read'})
        messages.error(request, 'Failed to mark notifications as read.')
    
    # Redirect based on user role
    if request.user.role == 'passenger':
        return redirect('passenger_notifications')
    else:
        return redirect('admin_notifications')
    
    return JsonResponse({'buses': buses_data})


@login_required
def driver_manual_tracking(request):
    """
    Driver manual tracking interface
    """
    if request.user.role != 'driver':
        messages.error(request, 'Access denied. Driver role required.')
        return redirect('dashboard')
    
    # Get driver's bus
    try:
        driver_bus = Bus.objects.get(driver=request.user)
    except Bus.DoesNotExist:
        messages.error(request, 'No bus assigned to you.')
        return redirect('driver_dashboard')
    
    # Get today's schedule for this bus
    today = timezone.now().date()
    today_schedule = Schedule.objects.filter(
        bus=driver_bus,
        departure_time__date=today
    ).first()
    
    # Get or create trip state
    trip_state = None
    if today_schedule:
        trip_state, created = TripState.objects.get_or_create(
            schedule=today_schedule,
            bus=driver_bus,
            driver=request.user,
            defaults={
                'trip_status': 'not_started',
                'bus_status': 'at_depot'
            }
        )
    
    context = {
        'bus': driver_bus,
        'schedule': today_schedule,
        'trip_state': trip_state,
    }
    
    return render(request, 'transiteaseapp/driver/manual_tracking.html', context)


@login_required
def driver_trip_action(request):
    """
    Handle driver trip actions (start, reach_stop, next_stop, end)
    """
    if request.user.role != 'driver':
        return JsonResponse({'status': 'error', 'message': 'Access denied'})
    
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Invalid request method'})
    
    action = request.POST.get('action')
    trip_id = request.POST.get('trip_id')
    
    try:
        trip_state = TripState.objects.get(id=trip_id, driver=request.user)
        
        if action == 'start_trip':
            trip_state.start_trip()
            message = 'Trip started successfully!'
            
        elif action == 'reach_stop':
            stop_id = request.POST.get('stop_id')
            if stop_id:
                stop = Stop.objects.get(id=stop_id)
                trip_state.reach_stop(stop)
                message = f'Reached {stop.name} successfully!'
            else:
                return JsonResponse({'status': 'error', 'message': 'Stop ID required'})
                
        elif action == 'next_stop':
            if trip_state.move_to_next_stop():
                next_stop_name = trip_state.current_stop.name if trip_state.current_stop else 'Unknown'
                message = f'Moving to {next_stop_name}'
            else:
                message = 'No more stops available'
                
        elif action == 'end_trip':
            trip_state.end_trip()
            message = 'Trip completed successfully!'
            
        else:
            return JsonResponse({'status': 'error', 'message': 'Invalid action'})
        
        # Update passengers count if provided
        passengers_count = request.POST.get('passengers_count')
        if passengers_count:
            try:
                trip_state.passengers_count = int(passengers_count)
                trip_state.save()
            except ValueError:
                pass
        
        return JsonResponse({
            'status': 'success',
            'message': message,
            'trip_status': trip_state.trip_status,
            'bus_status': trip_state.bus_status,
            'current_stop': trip_state.current_stop.name if trip_state.current_stop else None,
            'next_stop': trip_state.next_stop.name if trip_state.next_stop else None,
            'progress_percentage': trip_state.progress_percentage
        })
        
    except TripState.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Trip not found'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)})


@login_required
def manual_tracking_passenger_view(request, bus_id):
    """
    Passenger view for manual tracking data
    """
    try:
        bus = get_object_or_404(Bus, id=bus_id)
        
        # Get today's trip state for this bus
        today = timezone.now().date()
        trip_state = TripState.objects.filter(
            bus=bus,
            created_at__date=today
        ).first()
        
        # Get schedule information
        schedule = None
        if trip_state and trip_state.schedule:
            schedule = trip_state.schedule
        else:
            # Fallback to regular schedule lookup
            schedule = Schedule.objects.filter(
                bus=bus,
                departure_time__date=today
            ).first()
        
        context = {
            'bus': bus,
            'schedule': schedule,
            'trip_state': trip_state,
            'manual_tracking': True,
        }
        
        return render(request, 'transiteaseapp/passenger/manual_tracking.html', context)
        
    except Exception as e:
        messages.error(request, f'Unable to load tracking: {str(e)}')
        return redirect('passenger_dashboard')


# Assistance Location Input View
@login_required
def assistance_location_input(request):
    if request.user.role != 'assistance':
        messages.error(request, 'Access denied.')
        return redirect('login')
    
    # Get all buses for selection
    buses = Bus.objects.all().order_by('bus_number')
    
    context = {
        'buses': buses,
    }
    return render(request, 'transiteaseapp/assistance/location_input.html', context)


# Chrome DevTools View
def chrome_devtools(request):
    """Chrome DevTools discovery endpoint"""
    return HttpResponse(
        json.dumps({
            "name": "TransitEase",
            "version": "1.0.0",
            "description": "TransitEase Bus Travel Management System",
            "devtools": {
                "type": "web",
                "url": "http://127.0.0.1:8000"
            }
        }),
        content_type="application/json"
    )


