from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'ws/bus-location/(?P<bus_id>\w+)/$', consumers.BusLocationConsumer.as_asgi()),
    re_path(r'ws/live-tracking/(?P<schedule_id>\w+)/$', consumers.LiveTrackingConsumer.as_asgi()),
]
