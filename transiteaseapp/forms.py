from django import forms
from django.contrib.auth.forms import UserCreationForm
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Layout, Submit, Field, Div
from .models import User, Complaint, DelayReport, Feedback

class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'phone', 'address', 'profile_photo']
        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your first name'
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your last name'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your email address'
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your phone number'
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your address',
                'rows': 3
            }),
            'profile_photo': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': 'image/jpeg,image/jpg,image/png'
            })
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['first_name'].required = True
        self.fields['last_name'].required = True
        self.fields['email'].required = True
        self.fields['phone'].required = False
        self.fields['address'].required = False
        self.fields['profile_photo'].required = False
    
    def clean_email(self):
        email = self.cleaned_data.get('email')
        if email and User.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('This email is already in use.')
        return email
    
    def clean_profile_photo(self):
        photo = self.cleaned_data.get('profile_photo')
        
        # Only validate if a new file is uploaded
        if photo and hasattr(photo, 'content_type'):
            # Check file size (2MB limit)
            if photo.size > 2 * 1024 * 1024:
                raise forms.ValidationError('Photo size must be less than 2MB.')
            
            # Check file type
            allowed_types = ['image/jpeg', 'image/jpg', 'image/png']
            if photo.content_type not in allowed_types:
                raise forms.ValidationError('Only JPEG and PNG images are allowed.')
        
        return photo

class CustomUserCreationForm(forms.ModelForm):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'w-full px-4 py-3 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent',
            'placeholder': 'Enter your email address'
        })
    )
    phone = forms.CharField(
        max_length=15,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'w-full px-4 py-3 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent',
            'placeholder': 'Enter your phone number',
            'pattern': '[+]?[0-9]{10,15}'
        })
    )
    password1 = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'w-full px-4 py-3 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent',
            'placeholder': 'Create a password'
        })
    )
    password2 = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'w-full px-4 py-3 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent',
            'placeholder': 'Confirm your password'
        })
    )
    
    class Meta:
        model = User
        fields = ('username', 'email', 'phone')
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Remove crispy forms helper
        self.helper = None
        
        # Add placeholders and classes to username field
        self.fields['username'].widget.attrs.update({
            'class': 'w-full px-4 py-3 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent',
            'placeholder': 'Choose a username'
        })
    
    def clean_email(self):
        email = self.cleaned_data.get('email')
        if email:
            # Basic email format validation
            if not '@' in email or not '.' in email.split('@')[1]:
                raise forms.ValidationError('Please enter a valid email address.')
            
            # Check for common email domains
            domain = email.split('@')[1].lower()
            common_domains = ['gmail.com', 'yahoo.com', 'outlook.com', 'hotmail.com', 'rediff.com', 
                            'gmail.co.in', 'yahoo.co.in', 'outlook.in', 'hotmail.co.in']
            
            if not any(domain.endswith(common_domain) for common_domain in common_domains):
                # Allow other domains but show a warning
                pass
            
            # Check if email already exists
            if User.objects.filter(email=email).exists():
                raise forms.ValidationError('An account with this email already exists.')
        
        return email
    
    def clean_phone(self):
        phone = self.cleaned_data.get('phone')
        if phone:
            # Remove all non-digit characters
            phone_digits = ''.join(filter(str.isdigit, phone))
            
            # Check if it's a valid Indian phone number
            if len(phone_digits) < 10 or len(phone_digits) > 12:
                raise forms.ValidationError('Please enter a valid 10-digit phone number.')
            
            # If 11 digits, assume it starts with 0
            if len(phone_digits) == 11:
                if not phone_digits.startswith('0'):
                    raise forms.ValidationError('Please enter a valid phone number.')
                phone_digits = phone_digits[1:]  # Remove the leading 0
            
            # If 12 digits, assume it starts with 91
            elif len(phone_digits) == 12:
                if not phone_digits.startswith('91'):
                    raise forms.ValidationError('Please enter a valid Indian phone number.')
                phone_digits = phone_digits[2:]  # Remove the leading 91
            
            # Format the phone number
            formatted_phone = f"+91{phone_digits}"
            
            # Check if phone already exists
            if User.objects.filter(phone=formatted_phone).exists():
                raise forms.ValidationError('An account with this phone number already exists.')
            
            return formatted_phone
        
        return phone
    
    def clean_password2(self):
        password1 = self.cleaned_data.get('password1')
        password2 = self.cleaned_data.get('password2')
        
        if password1 and password2:
            if password1 != password2:
                raise forms.ValidationError("Passwords don't match.")
            
            # Password strength validation
            if len(password1) < 8:
                raise forms.ValidationError("Password must be at least 8 characters long.")
            
            if not any(char.isdigit() for char in password1):
                raise forms.ValidationError("Password must contain at least one number.")
            
            if not any(char.isupper() for char in password1):
                raise forms.ValidationError("Password must contain at least one uppercase letter.")
            
            if not any(char.islower() for char in password1):
                raise forms.ValidationError("Password must contain at least one lowercase letter.")
        
        return password2
    
    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user

class UserLoginForm(forms.Form):
    username = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'placeholder': 'Enter username'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'placeholder': 'Enter password'}))
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.layout = Layout(
            Field('username', placeholder='Enter username'),
            Field('password', placeholder='Enter password'),
            Submit('submit', 'Login', css_class='w-full bg-blue-600 text-white py-2 px-4 rounded hover:bg-blue-700')
        )

class ComplaintForm(forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ['subject', 'description', 'priority', 'bus_number', 'route_name']
        widgets = {
            'subject': forms.TextInput(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
                'placeholder': 'Enter complaint subject'
            }),
            'description': forms.Textarea(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
                'placeholder': 'Describe your issue in detail including what happened, when, and where',
                'rows': '5'
            }),
            'priority': forms.Select(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
            }),
            'bus_number': forms.TextInput(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
                'placeholder': 'e.g., MH-01-AB-1234'
            }),
            'route_name': forms.TextInput(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
                'placeholder': 'e.g., Dadar to Churchgate'
            })
        }

class DelayReportForm(forms.ModelForm):
    class Meta:
        model = DelayReport
        fields = ['delay_minutes', 'reason']
        widgets = {
            'delay_minutes': forms.NumberInput(attrs={'placeholder': 'Enter delay in minutes', 'min': '1'}),
            'reason': forms.Textarea(attrs={'placeholder': 'Explain the reason for delay', 'rows': '3'})
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.layout = Layout(
            Field('delay_minutes', placeholder='Enter delay in minutes', min='1'),
            Field('reason', placeholder='Explain the reason for delay', rows='3'),
            Submit('submit', 'Report Delay', css_class='w-full bg-yellow-600 text-white py-2 px-4 rounded hover:bg-yellow-700')
        )

class FeedbackForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ['subject', 'description', 'rating', 'comments']
        widgets = {
            'subject': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Enter a brief subject for your feedback'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-textarea',
                'placeholder': 'Share your detailed feedback and experience...',
                'rows': '10'
            }),
            'rating': forms.Select(attrs={'class': 'form-select'}, choices=Feedback.RATING_CHOICES),
            'comments': forms.Textarea(attrs={
                'class': 'form-textarea',
                'placeholder': 'Any additional comments (optional)',
                'rows': '3'
            })
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.layout = Layout(
            Field('subject'),
            Field('description'),
            Field('rating'),
            Field('comments', placeholder='Any additional comments (optional)', rows='3'),
            Submit('submit', 'Submit Feedback', css_class='w-full bg-green-600 text-white py-2 px-4 rounded hover:bg-green-700')
        )
        
        # Make subject and description required
        self.fields['subject'].required = True
        self.fields['description'].required = True
        self.fields['rating'].required = True
        self.fields['comments'].required = False
