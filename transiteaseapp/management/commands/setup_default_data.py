from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from transiteaseapp.models import Bus, Route, Stop, Schedule, TicketType
from django.utils import timezone
from datetime import timedelta

User = get_user_model()

class Command(BaseCommand):
    help = 'Create default users and sample data for TransitEase'

    def handle(self, *args, **options):
        self.stdout.write('Setting up default TransitEase data...')
        
        # Create default users
        self.create_default_users()
        
        # Create sample data
        self.create_sample_data()
        
        self.stdout.write(self.style.SUCCESS('Default data setup complete!'))

    def create_default_users(self):
        users_data = [
            {
                'username': 'admin',
                'email': 'admin@transitease.com',
                'first_name': 'Admin',
                'last_name': 'User',
                'password': 'admin123',
                'role': 'admin',
                'is_verified': True,
                'is_staff': True,
                'is_superuser': True,
            },
            {
                'username': 'driver1',
                'email': 'driver1@transitease.com',
                'first_name': 'Driver',
                'last_name': 'One',
                'password': 'driver123',
                'role': 'driver',
                'is_verified': True,
            },
            {
                'username': 'assistance',
                'email': 'assistance@transitease.com',
                'first_name': 'Assistance',
                'last_name': 'Staff',
                'password': 'assistance123',
                'role': 'assistance',
                'is_verified': True,
            },
        ]

        for user_data in users_data:
            username = user_data.pop('username')
            password = user_data.pop('password')
            
            if not User.objects.filter(username=username).exists():
                user = User.objects.create_user(username=username, password=password, **user_data)
                self.stdout.write(f'Created user: {username} ({user.role})')
            else:
                self.stdout.write(f'User {username} already exists')

    def create_sample_data(self):
        # Create ticket types
        ticket_types_data = [
            {'name': 'Single Journey', 'type': 'single', 'price': 25.00, 'validity_days': None, 'description': 'One-way ticket for single journey'},
            {'name': 'Daily Pass', 'type': 'daily', 'price': 80.00, 'validity_days': 1, 'description': 'Unlimited travel for one day'},
            {'name': 'Weekly Pass', 'type': 'weekly', 'price': 400.00, 'validity_days': 7, 'description': 'Unlimited travel for one week'},
            {'name': 'Monthly Pass', 'type': 'monthly', 'price': 1200.00, 'validity_days': 30, 'description': 'Unlimited travel for one month'},
        ]

        for ticket_data in ticket_types_data:
            if not TicketType.objects.filter(name=ticket_data['name']).exists():
                TicketType.objects.create(**ticket_data)
                self.stdout.write(f'Created ticket type: {ticket_data["name"]}')

        # Create sample routes
        routes_data = [
            {
                'name': 'Mumbai Central - Andheri Route',
                'start_point': 'Mumbai Central',
                'end_point': 'Andheri',
                'distance': 15.5,
                'estimated_time': 45,
                'base_fare': 25.00,
                'status': 'active',
            },
            {
                'name': 'Bandra - Churchgate Route',
                'start_point': 'Bandra',
                'end_point': 'Churchgate',
                'distance': 12.3,
                'estimated_time': 35,
                'base_fare': 20.00,
                'status': 'active',
            },
            {
                'name': 'Dadar - Borivali Route',
                'start_point': 'Dadar',
                'end_point': 'Borivali',
                'distance': 18.7,
                'estimated_time': 40,
                'base_fare': 22.00,
                'status': 'active',
            },
        ]

        created_routes = []
        for route_data in routes_data:
            if not Route.objects.filter(name=route_data['name']).exists():
                route = Route.objects.create(**route_data)
                created_routes.append(route)
                self.stdout.write(f'Created route: {route.name}')
            else:
                route = Route.objects.get(name=route_data['name'])
                created_routes.append(route)

        # Create sample buses
        buses_data = [
            {'bus_number': 'MH-01-AB-1234', 'license_plate': 'MH01AB1234', 'capacity': 45, 'bus_type': 'AC', 'status': 'active'},
            {'bus_number': 'MH-01-CD-5678', 'license_plate': 'MH01CD5678', 'capacity': 50, 'bus_type': 'Non-AC', 'status': 'active'},
            {'bus_number': 'MH-01-EF-9012', 'license_plate': 'MH01EF9012', 'capacity': 40, 'bus_type': 'Deluxe', 'status': 'active'},
        ]

        driver = User.objects.filter(role='driver').first()
        created_buses = []
        for i, bus_data in enumerate(buses_data):
            if not Bus.objects.filter(license_plate=bus_data['license_plate']).exists():
                bus = Bus.objects.create(**bus_data)
                if driver and i == 0:  # Assign first bus to driver
                    bus.driver = driver
                    bus.save()
                created_buses.append(bus)
                self.stdout.write(f'Created bus: {bus.bus_number}')
            else:
                bus = Bus.objects.get(license_plate=bus_data['license_plate'])
                created_buses.append(bus)

        # Create sample stops for routes
        stops_data = [
            # Mumbai Central - Andheri Route
            [
                {'name': 'Mumbai Central', 'latitude': 19.0760, 'longitude': 72.8777, 'stop_order': 1, 'arrival_time_offset': 0},
                {'name': 'Worli', 'latitude': 19.0170, 'longitude': 72.8188, 'stop_order': 2, 'arrival_time_offset': 10},
                {'name': 'Bandra', 'latitude': 19.0596, 'longitude': 72.8295, 'stop_order': 3, 'arrival_time_offset': 25},
                {'name': 'Santacruz', 'latitude': 19.0700, 'longitude': 72.8400, 'stop_order': 4, 'arrival_time_offset': 35},
                {'name': 'Andheri', 'latitude': 19.1136, 'longitude': 72.8697, 'stop_order': 5, 'arrival_time_offset': 45},
            ],
            # Bandra - Churchgate Route
            [
                {'name': 'Bandra', 'latitude': 19.0596, 'longitude': 72.8295, 'stop_order': 1, 'arrival_time_offset': 0},
                {'name': 'Mahim', 'latitude': 19.0180, 'longitude': 72.8420, 'stop_order': 2, 'arrival_time_offset': 8},
                {'name': 'Dadar', 'latitude': 19.0170, 'longitude': 72.8420, 'stop_order': 3, 'arrival_time_offset': 15},
                {'name': 'Parel', 'latitude': 19.0000, 'longitude': 72.8400, 'stop_order': 4, 'arrival_time_offset': 25},
                {'name': 'Churchgate', 'latitude': 18.9330, 'longitude': 72.8250, 'stop_order': 5, 'arrival_time_offset': 35},
            ],
            # Dadar - Borivali Route
            [
                {'name': 'Dadar', 'latitude': 19.0170, 'longitude': 72.8420, 'stop_order': 1, 'arrival_time_offset': 0},
                {'name': 'Kurla', 'latitude': 19.0580, 'longitude': 72.8700, 'stop_order': 2, 'arrival_time_offset': 12},
                {'name': 'Andheri', 'latitude': 19.1136, 'longitude': 72.8697, 'stop_order': 3, 'arrival_time_offset': 25},
                {'name': 'Goregaon', 'latitude': 19.1660, 'longitude': 72.8500, 'stop_order': 4, 'arrival_time_offset': 32},
                {'name': 'Borivali', 'latitude': 19.2300, 'longitude': 72.8500, 'stop_order': 5, 'arrival_time_offset': 40},
            ],
        ]

        for i, (route, stops_list) in enumerate(zip(created_routes, stops_data)):
            for stop_data in stops_list:
                if not Stop.objects.filter(route=route, name=stop_data['name']).exists():
                    Stop.objects.create(route=route, **stop_data)

        # Create sample schedules
        if created_buses and created_routes and driver:
            base_time = timezone.now().replace(hour=8, minute=0, second=0, microsecond=0)
            
            for i in range(3):  # Create 3 schedules for today
                departure_time = base_time + timedelta(hours=i*2)
                arrival_time = departure_time + timedelta(minutes=created_routes[i % len(created_routes)].estimated_time)
                
                if not Schedule.objects.filter(
                    bus=created_buses[i % len(created_buses)],
                    route=created_routes[i % len(created_routes)],
                    departure_time=departure_time
                ).exists():
                    Schedule.objects.create(
                        bus=created_buses[i % len(created_buses)],
                        route=created_routes[i % len(created_routes)],
                        departure_time=departure_time,
                        arrival_time=arrival_time,
                        assigned_driver=driver if i == 0 else None,
                        status='scheduled'
                    )
                    self.stdout.write(f'Created schedule for {created_routes[i % len(created_routes)].name}')

        self.stdout.write('Sample data creation completed!')
