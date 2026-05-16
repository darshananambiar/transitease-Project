"""
Custom CORS Middleware for TransitEase
Handles CORS headers for cross-origin requests
"""

from django.http import HttpResponse


class CorsMiddleware:
    """
    Custom CORS middleware to handle cross-origin requests
    """
    
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Handle preflight requests
        if request.method == 'OPTIONS':
            response = HttpResponse()
            response['Access-Control-Allow-Origin'] = self.get_origin(request)
            response['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
            response['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With'
            response['Access-Control-Allow-Credentials'] = 'true'
            return response
        
        response = self.get_response(request)
        
        # Add CORS headers
        response['Access-Control-Allow-Origin'] = self.get_origin(request)
        response['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
        response['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With'
        response['Access-Control-Allow-Credentials'] = 'true'
        
        return response
    
    def get_origin(self, request):
        origin = request.META.get('HTTP_ORIGIN')
        
        # Allow localhost on any port for development
        if origin and ('localhost' in origin or '127.0.0.1' in origin):
            return origin
        
        # Production origins
        allowed_origins = [
            'http://localhost:3000',
            'http://127.0.0.1:3000', 
            'http://localhost:8000',
            'http://127.0.0.1:8000',
        ]
        
        return origin if origin in allowed_origins else allowed_origins[0] if allowed_origins else None
