from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.forms import ValidationError
from django.core.exceptions import ValidationError
from django.utils import timezone

#  User 
class CustomUserManager(BaseUserManager):
    def create_user(self, username, email, password=None, **extra_fields):
        if not email:
            raise ValueError("The Email field is required")
        email = self.normalize_email(email)
        user = self.model(username=username, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', 'admin')
        return self.create_user(username, email, password, **extra_fields)


class User(AbstractUser):
    ROLE_CHOICES = (
        ('admin', 'Admin'),
        ('user', 'User'),
    )

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='user')

    objects = CustomUserManager()

    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = ['email']

    def __str__(self):
        return self.username


#  Feedback 
class Feedback(models.Model):
    MOOD_CHOICES = (
        ('happy', 'Happy'),
        ('normal', 'Normal'),
        ('gloomy', 'Gloomy'),
    )

    TYPE_CHOICES = (
        ('text', 'Text'),
        ('music', 'music'),
        ('video', 'Video'),
        ('game', 'Game'),
    )

    mood_category = models.CharField(max_length=10, choices=MOOD_CHOICES)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='text')
    message = models.TextField(blank=True, null=True, help_text="For text suggestions")
    music_link = models.URLField(blank=True, null=True)
    video_link = models.URLField(blank=True, null=True)
    game_link = models.URLField(blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)
    def __str__(self):
        return f"{self.mood_category} - {self.type} - {self.message[:30] if self.message else ''}"

    from django.core.exceptions import ValidationError

def clean(self):
    super().clean()
    if self.type == 'text' and not self.message:
        raise ValidationError("Text message is required for type 'text'.")
    if self.type == 'music' and not self.music_link:
        raise ValidationError("Music link is required for type 'music'.")
    if self.type == 'video' and not self.video_link:
        raise ValidationError("Video link is required for type 'video'.")
    if self.type == 'game' and not self.game_link:
        raise ValidationError("Game link is required for type 'game'.")



#  Diary Entry 
class DiaryEntry(models.Model):
    MOOD_CHOICES = (
        ('happy', 'Happy'),
        ('normal', 'Normal'),
        ('gloomy', 'Gloomy'),
    )


    user = models.ForeignKey(User, on_delete=models.CASCADE)
    content = models.TextField()
    mood = models.CharField(max_length=10, choices=MOOD_CHOICES)
    created_at = models.DateTimeField(default=timezone.now)
    feedback = models.ForeignKey(Feedback, null=True, blank=True, on_delete=models.SET_NULL)

    def __str__(self):
        return f"{self.user.username} - {self.mood} - {self.created_at.date()}"


# - Therapist Contact 
class TherapistContact(models.Model):
    name = models.CharField(max_length=100)
    contact_info = models.CharField(max_length=100)
    location = models.CharField(max_length=100, blank=True, null=True)

    def __str__(self):
        return f"{self.name} - {self.contact_info}"
    
    
# User Report/Complaint 
class UserReport(models.Model):
    REPORT_TYPE_CHOICES = (
        ('bug', 'Bug Report'),
        ('suggestion', 'Suggestion'),
        ('complaint', 'Complaint'),
        ('general', 'General Feedback'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, help_text="The user who submitted the report.")
    report_type = models.CharField(max_length=20, choices=REPORT_TYPE_CHOICES, default='general')
    subject = models.CharField(max_length=255, help_text="A brief summary of the report.")
    message = models.TextField(help_text="Detailed description of the issue or feedback.")
    submitted_at = models.DateTimeField(auto_now_add=True)
    is_resolved = models.BooleanField(default=False)

    def __str__(self):
        return f"[{self.report_type.upper()}] by {self.user.username} on {self.submitted_at.date()}"
