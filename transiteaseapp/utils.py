import qrcode
import io
import base64
from django.conf import settings
import os

def generate_qr_code(ticket):
    """
    Generate QR code for ticket verification
    """
    # Create QR code data with ticket verification URL
    from django.urls import reverse
    ticket_url = f"{settings.BASE_URL}{reverse('ticket_detail', kwargs={'ticket_id': ticket.booking_id})}"
    
    # Create QR code instance
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    
    # Add data and optimize
    qr.add_data(ticket_url)
    qr.make(fit=True)
    
    # Create image
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Convert to base64 for embedding in HTML
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    img_str = base64.b64encode(buffer.getvalue()).decode()
    
    return f"data:image/png;base64,{img_str}"

def generate_qr_code_file(ticket, save_path=None):
    """
    Generate QR code and save to file
    """
    qr_data = f"""
    TRANSITEASE TICKET
    Booking ID: {ticket.booking_id}
    Route: {ticket.route.name}
    From: {ticket.from_stop.name}
    To: {ticket.to_stop.name}
    Date: {ticket.journey_date}
    Status: {ticket.status}
    Price: ₹{ticket.price}
    Passenger: {ticket.passenger.username}
    """
    
    # Create QR code instance
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    
    # Add data and optimize
    qr.add_data(qr_data.strip())
    qr.make(fit=True)
    
    # Create image
    img = qr.make_image(fill_color="black", back_color="white")
    
    if save_path:
        # Save to file
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        img.save(save_path, format='PNG')
        return save_path
    else:
        # Return as bytes
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        return buffer.getvalue()

def verify_qr_code(qr_data):
    """
    Verify QR code data for ticket validation
    """
    try:
        lines = qr_data.strip().split('\n')
        ticket_info = {}
        
        for line in lines:
            if ':' in line:
                key, value = line.split(':', 1)
                ticket_info[key.strip()] = value.strip()
        
        # Extract booking ID
        booking_id = ticket_info.get('Booking ID')
        if not booking_id:
            return None, "Invalid QR code format"
        
        return booking_id, None
        
    except Exception as e:
        return None, f"Error parsing QR code: {str(e)}"
