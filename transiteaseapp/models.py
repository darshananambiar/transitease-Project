from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
import uuid

class User(AbstractUser):
    ROLE_CHOICES = [
        ('admin', 'Admin'),
        ('driver', 'Driver'),
        ('assistance', 'Assistance'),
        ('passenger', 'Passenger'),
    ]
    
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='passenger')
    phone = models.CharField(max_length=15, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    profile_photo = models.ImageField(
        upload_to='profile_photos/',
        blank=True, 
        null=True,
        default='profile_photos/default.jpg'
    )
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.username} ({self.role})"

class Bus(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('maintenance', 'Maintenance'),
    ]
    
    FARE_TYPE_CHOICES = [
        ('standard', 'Standard'),
        ('premium', 'Premium'),
        ('economy', 'Economy'),
    ]
    
    bus_number = models.CharField(max_length=20, unique=True)
    license_plate = models.CharField(max_length=20, unique=True)
    capacity = models.IntegerField()
    bus_type = models.CharField(max_length=50)  # AC, Non-AC, Deluxe, etc.
    fare_type = models.CharField(max_length=20, choices=FARE_TYPE_CHOICES, default='standard')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    driver = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, limit_choices_to={'role': 'driver'})
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Bus {self.bus_number} - {self.license_plate}"

class Route(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('inactive', 'Inactive'),
    ]
    
    name = models.CharField(max_length=100)
    start_point = models.CharField(max_length=200)
    end_point = models.CharField(max_length=200)
    distance = models.FloatField(help_text="Distance in km")
    estimated_time = models.IntegerField(help_text="Estimated time in minutes")
    base_fare = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} - {self.start_point} to {self.end_point}"

class Stop(models.Model):
    name = models.CharField(max_length=200)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name='stops')
    stop_order = models.IntegerField()
    arrival_time_offset = models.IntegerField(help_text="Minutes from route start")

    def __str__(self):
        return f"{self.name} (Stop {self.stop_order})"

class BusStopPricing(models.Model):
    """Model for storing pricing between stops for specific buses"""
    bus = models.ForeignKey(Bus, on_delete=models.CASCADE, related_name='stop_pricing')
    route = models.ForeignKey(Route, on_delete=models.CASCADE)
    from_stop = models.ForeignKey(Stop, on_delete=models.CASCADE, related_name='from_pricing')
    to_stop = models.ForeignKey(Stop, on_delete=models.CASCADE, related_name='to_pricing')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    distance_km = models.FloatField(help_text="Distance between stops in km")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ['bus', 'from_stop', 'to_stop']
        ordering = ['from_stop__stop_order', 'to_stop__stop_order']
    
    def __str__(self):
        return f"{self.bus.bus_number}: {self.from_stop.name} to {self.to_stop.name} - ₹{self.price}"

class Schedule(models.Model):
    STATUS_CHOICES = [
        ('scheduled', 'Scheduled'),
        ('running', 'Running'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    
    bus = models.ForeignKey(Bus, on_delete=models.CASCADE)
    route = models.ForeignKey(Route, on_delete=models.CASCADE)
    departure_time = models.DateTimeField()
    arrival_time = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='scheduled')
    assigned_driver = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, limit_choices_to={'role': 'driver'})
    assistance = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assisted_schedules', limit_choices_to={'role': 'assistance'})
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.bus.bus_number} - {self.route.name} at {self.departure_time}"

class TicketType(models.Model):
    TYPE_CHOICES = [
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('single', 'Single Journey'),
    ]
    
    name = models.CharField(max_length=50)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    validity_days = models.IntegerField(null=True, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} - ₹{self.price}"

class Ticket(models.Model):
    STATUS_CHOICES = [
        ('booked', 'Booked'),
        ('paid', 'Paid'),
        ('used', 'Used'),
        ('expired', 'Expired'),
        ('cancelled', 'Cancelled'),
        ('refunded', 'Refunded'),
    ]
    
    booking_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    passenger = models.ForeignKey(User, on_delete=models.CASCADE, limit_choices_to={'role': 'passenger'})
    ticket_type = models.ForeignKey(TicketType, on_delete=models.CASCADE)
    route = models.ForeignKey(Route, on_delete=models.CASCADE)
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, null=True, blank=True)
    from_stop = models.ForeignKey(Stop, on_delete=models.CASCADE, related_name='from_tickets')
    to_stop = models.ForeignKey(Stop, on_delete=models.CASCADE, related_name='to_tickets')
    journey_date = models.DateField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='booked')
    qr_code = models.CharField(max_length=200, blank=True, null=True)
    booked_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_tickets')

    def __str__(self):
        return f"Ticket {self.booking_id} - {self.passenger.username}"

class Payment(models.Model):
    PAYMENT_METHODS = [
        ('gpay', 'Google Pay'),
        ('upi', 'UPI'),
        ('card', 'Credit/Debit Card'),
        ('netbanking', 'Net Banking'),
        ('razorpay', 'Razorpay'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    ]
    
    payment_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS, default='razorpay')
    razorpay_order_id = models.CharField(max_length=200, blank=True, null=True)
    razorpay_payment_id = models.CharField(max_length=200, blank=True, null=True)
    transaction_id = models.CharField(max_length=200, blank=True, null=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    payment_details = models.JSONField(default=dict, blank=True)  # Store method-specific details
    payment_date = models.DateTimeField(auto_now_add=True)
    refund_date = models.DateTimeField(null=True, blank=True)
    refund_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    def __str__(self):
        return f"Payment {self.payment_id} - ₹{self.amount} ({self.get_payment_method_display()})"

class Complaint(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('resolved', 'Resolved'),
        ('closed', 'Closed'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('urgent', 'Urgent'),
    ]
    
    complaint_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    passenger = models.ForeignKey(User, on_delete=models.CASCADE, limit_choices_to={'role': 'passenger'})
    subject = models.CharField(max_length=200)
    description = models.TextField()
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    bus_number = models.CharField(max_length=20, blank=True, null=True, help_text="Bus number if applicable")
    route_name = models.CharField(max_length=100, blank=True, null=True, help_text="Route name if applicable")
    incident_time = models.DateTimeField(null=True, blank=True, help_text="Date and time of incident")
    contact_preference = models.CharField(max_length=10, choices=[('email', 'Email'), ('phone', 'Phone'), ('both', 'Both')], default='email')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_complaints', limit_choices_to={'role__in': ['admin', 'assistance']})
    admin_response = models.TextField(blank=True, null=True)
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='resolved_complaints')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Complaint {self.complaint_id} - {self.subject}"

class DelayReport(models.Model):
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE)
    driver = models.ForeignKey(User, on_delete=models.CASCADE, limit_choices_to={'role': 'driver'})
    delay_minutes = models.IntegerField()
    reason = models.TextField()
    reported_at = models.DateTimeField(auto_now_add=True)
    notification_sent = models.BooleanField(default=False)
    passengers_notified = models.IntegerField(default=0)

    def __str__(self):
        return f"Delay Report - {self.schedule.bus.bus_number} - {self.delay_minutes} mins"

class DriverProfile(models.Model):
    LICENSE_TYPES = [
        ('heavy', 'Heavy Vehicle License'),
        ('light', 'Light Vehicle License'),
        ('commercial', 'Commercial License'),
        ('international', 'International License')
    ]
    
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='driver_profile')
    license_number = models.CharField(max_length=50, unique=True)
    license_type = models.CharField(max_length=20, choices=LICENSE_TYPES)
    license_expiry = models.DateField()
    years_of_experience = models.IntegerField(default=0)
    total_trips_completed = models.IntegerField(default=0)
    total_passengers_served = models.IntegerField(default=0)
    average_rating = models.DecimalField(max_digits=3, decimal_places=2, default=0.0)
    certifications = models.TextField(blank=True, help_text="Comma-separated list of certifications")
    emergency_contact = models.CharField(max_length=100, blank=True)
    emergency_phone = models.CharField(max_length=15, blank=True)
    date_joined = models.DateField(auto_now_add=True)
    last_trip_date = models.DateTimeField(null=True, blank=True)
    is_active_driver = models.BooleanField(default=True)
    
    def __str__(self):
        return f"Driver Profile - {self.user.username}"
    
    @property
    def current_bus(self):
        return Bus.objects.filter(driver=self.user, status='active').first()
    
    @property
    def assigned_routes(self):
        return Route.objects.filter(
            schedule__assigned_driver=self.user,
            schedule__status__in=['scheduled', 'running']
        ).distinct()
    
    @property
    def today_schedule(self):
        from django.utils import timezone
        today = timezone.now().date()
        return Schedule.objects.filter(
            assigned_driver=self.user,
            departure_time__date=today
        ).order_by('departure_time')
    
    @property
    def completed_trips_count(self):
        return Schedule.objects.filter(
            assigned_driver=self.user,
            status='completed'
        ).count()
    
    @property
    def delay_reports_count(self):
        return DelayReport.objects.filter(driver=self.user).count()
    
    @property
    def on_time_performance(self):
        total_trips = self.completed_trips_count
        if total_trips == 0:
            return 100.0
        delayed_trips = self.delay_reports_count
        return round(((total_trips - delayed_trips) / total_trips) * 100, 1)

class Notification(models.Model):
    NOTIFICATION_TYPES = [
        ('delay', 'Bus Delay'),
        ('cancellation', 'Trip Cancellation'),
        ('emergency', 'Emergency Alert'),
        ('general', 'General Information')
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('urgent', 'Urgent')
    ]
    
    notification_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    notification_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPES, default='general')
    title = models.CharField(max_length=200)
    message = models.TextField()
    related_schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, null=True, blank=True)
    related_bus = models.ForeignKey(Bus, on_delete=models.CASCADE, null=True, blank=True)
    related_delay_report = models.ForeignKey(DelayReport, on_delete=models.CASCADE, null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_notifications')
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')

    def __str__(self):
        return f"{self.title} - {self.created_at.strftime('%Y-%m-%d %H:%M')}"

class NotificationRecipient(models.Model):
    DELIVERY_STATUS = [
        ('sent', 'Sent'),
        ('delivered', 'Delivered'),
        ('read', 'Read'),
        ('failed', 'Failed')
    ]
    
    DELIVERY_METHODS = [
        ('app', 'App'),
        ('email', 'Email'),
        ('sms', 'SMS')
    ]
    
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name='recipients')
    recipient = models.ForeignKey(User, on_delete=models.CASCADE)
    status = models.CharField(max_length=10, choices=DELIVERY_STATUS, default='sent')
    sent_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)
    delivery_method = models.CharField(max_length=10, choices=DELIVERY_METHODS, default='app')
    delivery_attempts = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.recipient.username} - {self.notification.title[:20]}..."

    class Meta:
        unique_together = ['notification', 'recipient']

class Feedback(models.Model):
    RATING_CHOICES = [
        (1, '1 - Poor'),
        (2, '2 - Fair'),
        (3, '3 - Good'),
        (4, '4 - Very Good'),
        (5, '5 - Excellent'),
    ]
    
    STATUS_CHOICES = [
        ('new', 'New'),
        ('reviewed', 'Reviewed'),
        ('responded', 'Responded'),
        ('resolved', 'Resolved'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('urgent', 'Urgent'),
    ]
    
    feedback_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, limit_choices_to={'role__in': ['passenger', 'driver']})
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, null=True, blank=True)
    subject = models.CharField(max_length=200, default='General Feedback', help_text="Brief subject of feedback")
    description = models.TextField(default='', help_text="Detailed feedback description")
    rating = models.IntegerField(choices=RATING_CHOICES)
    comments = models.TextField(blank=True, help_text="Additional comments (optional)")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')
    category = models.CharField(max_length=50, blank=True, help_text="Feedback category for organization")
    admin_response = models.TextField(blank=True, help_text="Admin response to the feedback")
    responded_at = models.DateTimeField(null=True, blank=True)
    responded_by = models.ForeignKey(User, null=True, blank=True, 
                                   related_name='responded_feedback', 
                                   on_delete=models.SET_NULL,
                                   limit_choices_to={'role__in': ['admin', 'assistance']})
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Feedback {self.feedback_id} - {self.rating}/5"
    
    @property
    def is_responded(self):
        return bool(self.admin_response and self.responded_at)
    
    @property
    def response_time_hours(self):
        if self.responded_at:
            return (self.responded_at - self.created_at).total_seconds() / 3600
        return None

class UrgentRequest(models.Model):
    URGENCY_LEVELS = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ]
    
    REQUEST_TYPES = [
        ('technical', 'Technical Issue'),
        ('emergency', 'Emergency'),
        ('schedule', 'Schedule Problem'),
        ('other', 'Other'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('resolved', 'Resolved'),
        ('closed', 'Closed'),
    ]
    
    request_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    subject = models.CharField(max_length=200)
    message = models.TextField()
    urgency_level = models.CharField(max_length=10, choices=URGENCY_LEVELS, default='medium')
    request_type = models.CharField(max_length=20, choices=REQUEST_TYPES, default='other')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    admin_response = models.TextField(blank=True, null=True)
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='admin_responses')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Urgent Request {self.request_id} - {self.subject}"


class TripState(models.Model):
    TRIP_STATUS_CHOICES = [
        ('not_started', 'Not Started'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
    ]
    
    BUS_STATUS_CHOICES = [
        ('at_depot', 'At Depot'),
        ('en_route', 'En Route'),
        ('at_stop', 'At Stop'),
        ('completed', 'Trip Completed'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schedule = models.ForeignKey('Schedule', on_delete=models.CASCADE, null=True, blank=True)
    bus = models.ForeignKey('Bus', on_delete=models.CASCADE)
    driver = models.ForeignKey(User, on_delete=models.CASCADE, limit_choices_to={'role': 'driver'})
    
    # Trip status
    trip_status = models.CharField(max_length=20, choices=TRIP_STATUS_CHOICES, default='not_started')
    bus_status = models.CharField(max_length=20, choices=BUS_STATUS_CHOICES, default='at_depot')
    
    # Stop tracking
    current_stop = models.ForeignKey('Stop', on_delete=models.SET_NULL, null=True, blank=True, related_name='current_trips')
    next_stop = models.ForeignKey('Stop', on_delete=models.SET_NULL, null=True, blank=True, related_name='next_trips')
    stop_index = models.IntegerField(default=-1)  # Current stop index in route
    
    # Timestamps
    trip_started_at = models.DateTimeField(null=True, blank=True)
    trip_completed_at = models.DateTimeField(null=True, blank=True)
    last_stop_reached_at = models.DateTimeField(null=True, blank=True)
    last_updated_at = models.DateTimeField(auto_now=True)
    
    # Additional info
    passengers_count = models.IntegerField(default=0)
    notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Trip {self.id} - Bus {self.bus.bus_number} ({self.trip_status})"
    
    @property
    def is_active(self):
        return self.trip_status == 'in_progress'
    
    @property
    def progress_percentage(self):
        """Calculate trip progress based on stops completed"""
        if not self.schedule or not self.schedule.route:
            return 0
        
        total_stops = self.schedule.route.stops.count()
        if total_stops == 0:
            return 0
        
        completed_stops = max(0, self.stop_index + 1)
        return min(100, (completed_stops / total_stops) * 100)
    
    def start_trip(self):
        """Start the trip"""
        self.trip_status = 'in_progress'
        self.bus_status = 'en_route'
        self.trip_started_at = timezone.now()
        self.stop_index = -1
        self.save()
    
    def reach_stop(self, stop):
        """Mark current stop as reached"""
        self.current_stop = stop
        self.bus_status = 'at_stop'
        self.last_stop_reached_at = timezone.now()
        self.save()
    
    def move_to_next_stop(self):
        """Move to the next stop in the route"""
        if not self.schedule or not self.schedule.route:
            return False
        
        stops = list(self.schedule.route.stops.order_by('stop_order'))
        next_index = self.stop_index + 1
        
        if next_index < len(stops):
            self.stop_index = next_index
            self.current_stop = stops[next_index]
            self.next_stop = stops[next_index + 1] if next_index + 1 < len(stops) else None
            self.bus_status = 'en_route'
            self.save()
            return True
        return False
    
    def end_trip(self):
        """End the trip"""
        self.trip_status = 'completed'
        self.bus_status = 'completed'
        self.trip_completed_at = timezone.now()
        self.save()
