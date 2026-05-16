from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    # Home Page
    path('', views.home_view, name='home'),
    # Authentication
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/', views.register_view, name='register'),
    path('password_reset/', auth_views.PasswordResetView.as_view(), name='password_reset'),
    path('password_reset/done/', auth_views.PasswordResetDoneView.as_view(), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(), name='password_reset_complete'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    
    # Admin URLs
    path('admin/', views.admin_dashboard, name='admin_dashboard'),
    path('admin/manage-pricing/', views.manage_pricing, name='manage_pricing'),
    path('admin/api/bus-pricing/<int:bus_id>/', views.get_bus_pricing, name='get_bus_pricing'),
    path('admin/api/save-pricing/', views.save_bus_pricing, name='save_bus_pricing'),
    path('admin/api/delete-pricing/<int:pricing_id>/', views.delete_bus_pricing, name='delete_bus_pricing'),
    path('admin/api/generate-bulk-pricing/', views.generate_bulk_pricing, name='generate_bulk_pricing'),
    path('admin/buses/', views.bus_list, name='bus_list'),
    path('admin/buses/create/', views.bus_create, name='bus_create'),
    path('admin/buses/<int:bus_id>/edit/', views.bus_edit, name='bus_edit'),
    path('admin/buses/<int:bus_id>/delete/', views.bus_delete, name='bus_delete'),
    path('admin/routes/', views.route_list, name='route_list'),
    path('admin/routes/create/', views.route_create, name='route_create'),
    path('admin/routes/<int:route_id>/edit/', views.route_edit, name='route_edit'),
    path('admin/routes/<int:route_id>/delete/', views.route_delete, name='route_delete'),
    path('admin/routes/<int:route_id>/stops/', views.stop_list, name='stop_list'),
    path('admin/routes/<int:route_id>/stops/create/', views.stop_create, name='stop_create'),
    path('admin/routes/<int:route_id>/stops/<int:stop_id>/edit/', views.stop_edit, name='stop_edit'),
    path('admin/routes/<int:route_id>/stops/<int:stop_id>/delete/', views.stop_delete, name='stop_delete'),
    path('admin/schedules/', views.schedule_list, name='schedule_list'),
    path('admin/schedules/create/', views.schedule_create, name='schedule_create'),
    path('admin/schedules/<int:schedule_id>/edit/', views.schedule_edit, name='schedule_edit'),
    path('admin/schedules/<int:schedule_id>/delete/', views.schedule_delete, name='schedule_delete'),
    path('admin/users/', views.user_list, name='user_list'),
    path('admin/users/create/', views.user_create, name='user_create'),
    path('admin/users/<int:user_id>/edit/', views.user_edit, name='user_edit'),
    path('admin/users/<int:user_id>/delete/', views.user_delete, name='user_delete'),
    path('admin/complaints/', views.complaint_list, name='complaint_list'),
    path('admin/complaints/<uuid:complaint_id>/view/', views.complaint_detail, name='complaint_detail'),
    path('admin/complaints/<uuid:complaint_id>/assign/', views.complaint_assign, name='complaint_assign'),
    path('admin/complaints/<uuid:complaint_id>/update-status/', views.complaint_update_status, name='complaint_update_status'),
    path('admin/complaints/<uuid:complaint_id>/reassign/', views.reassign_complaint, name='admin_reassign_complaint'),
    path('admin/feedback/', views.admin_feedback_list, name='admin_feedback_list'),
    path('admin/feedback/<uuid:feedback_id>/', views.admin_feedback_detail, name='admin_feedback_detail'),
    path('admin/feedback/<uuid:feedback_id>/respond/', views.admin_feedback_respond, name='admin_feedback_respond'),
    path('admin/reports/', views.reports_dashboard, name='reports_dashboard'),
    
    # Driver URLs
    path('driver/', views.driver_dashboard, name='driver_dashboard'),
    path('driver/manual-tracking/', views.driver_manual_tracking, name='driver_manual_tracking'),
    path('driver/trip-action/', views.driver_trip_action, name='driver_trip_action'),
    path('driver/delay-report/', views.delay_report_create, name='delay_report_create'),
    path('driver/passenger-bookings/', views.passenger_bookings, name='passenger_bookings'),
    path('driver/contact-admin/', views.contact_admin, name='contact_admin'),
    path('driver/profile/', views.driver_profile, name='driver_profile'),
    path('driver/schedules/', views.driver_schedules, name='driver_schedules'),
    
    # Assistance URLs
    path('assistance/', views.assistance_dashboard, name='assistance_dashboard'),
    path('assistance/location-input/', views.assistance_location_input, name='assistance_location_input'),
    path('assistance/complaints/', views.assistance_complaints, name='assistance_complaints'),
    path('assistance/feedback/', views.admin_feedback_list, name='admin_feedback_list'),
    path('assistance/contact-admin/', views.contact_admin, name='contact_admin'),
    path('assistance/complaints/<uuid:complaint_id>/reassign/', views.reassign_complaint, name='reassign_complaint'),
    path('assistance/ticket-verification/', views.assistance_ticket_verification, name='assistance_ticket_verification'),
    path('assistance/ticket-search/', views.assistance_ticket_search, name='assistance_ticket_search'),
    path('assistance/today-tickets/', views.assistance_today_tickets, name='assistance_today_tickets'),
    path('assistance/bus-passengers/', views.assistance_bus_passengers, name='assistance_bus_passengers'),
    path('assistance/communication/', views.communication_center, name='communication_center'),
    path('assistance/api/send-notification/', views.send_communication_notification, name='send_communication_notification'),
    path('assistance/contact-admin/', views.contact_admin, name='assistance_contact_admin'),
    path('assistance/verify-qr/', views.verify_ticket_qr, name='verify_ticket_qr'),
    path('assistance/verify-manual/', views.manual_ticket_verify, name='manual_ticket_verify'),
    
    # API URLs
    path('api/buses/', views.api_buses, name='api_buses'),
    path('api/manual-tracking/<int:bus_id>/', views.api_manual_tracking_simulation, name='api_manual_tracking_simulation'),
    path('api/manual-tracking-simulation/<int:bus_id>/', views.api_manual_tracking_simulation, name='api_manual_tracking_simulation_url'),
    
    # Passenger URLs
    path('passenger/', views.passenger_dashboard, name='passenger_dashboard'),
    path('passenger/bus-search/', views.bus_search, name='bus_search'),
    path('passenger/book/<int:route_id>/', views.book_ticket, name='book_ticket'),
    path('passenger/select-seats/<uuid:ticket_id>/', views.select_seats, name='select_seats'),
    path('passenger/payment/<uuid:ticket_id>/', views.payment_process, name='payment_process'),
    path('passenger/confirm/<uuid:ticket_id>/', views.confirm_booking, name='confirm_booking'),
    path('api/get-stop-pricing/', views.get_stop_pricing, name='get_stop_pricing'),
    path('passenger/tickets/', views.passenger_tickets, name='passenger_tickets'),
    path('passenger/tickets/<uuid:ticket_id>/', views.ticket_detail, name='ticket_detail'),
    path('passenger/complaint/', views.complaint_create, name='complaint_create'),
    path('passenger/feedback/', views.feedback_create, name='feedback_create'),
    path('passenger/profile/', views.passenger_profile, name='passenger_profile'),
    path('passenger/notifications/', views.passenger_notifications, name='passenger_notifications'),
    path('passenger/manual-tracking/<int:bus_id>/', views.manual_tracking_passenger_view, name='manual_tracking_passenger'),
    path('passenger/verify-qr/', views.verify_ticket_qr, name='verify_ticket_qr'),
    path('passenger/verify-manual/', views.manual_ticket_verify, name='manual_ticket_verify'),
    
    # Notification URLs
    path('notifications/', views.admin_notifications, name='admin_notifications'),
    path('notifications/<uuid:notification_id>/mark-read/', views.mark_notification_read, name='mark_notification_read'),
    path('notifications/mark-all-read/', views.mark_all_notifications_read, name='mark_all_notifications_read'),
    
    # API URLs for Notifications
    path('api/unread-notifications-count/', views.unread_notifications_count, name='unread_notifications_count'),
    
    # Chrome DevTools endpoint
    path('.well-known/appspecific/com.chrome.devtools.json', views.chrome_devtools, name='chrome_devtools'),
]
