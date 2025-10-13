from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth import get_user_model
from journal.models import DiaryEntry, Feedback, TherapistContact
from django.db.models import Q,Count
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from transformers import pipeline
from django.utils import timezone
from datetime import timedelta, date
from django.db.models.functions import TruncDate
import re
from collections import Counter
from django.contrib.auth.hashers import make_password
from django.contrib.auth import update_session_auth_hash
import json
from django.http import JsonResponse
import random,json,calendar
from django.urls import reverse
from datetime import datetime




sentiment_analyzer = None

def get_sentiment_analyzer():
    global sentiment_analyzer
    if sentiment_analyzer is None:
        from transformers import pipeline
        sentiment_analyzer = pipeline(
            "sentiment-analysis",
            model="cardiffnlp/twitter-roberta-base-sentiment-latest"
        )
    return sentiment_analyzer








User = get_user_model()

# Home Page
def home(request):
    return render(request, "home.html")

# User Registration
def register_view(request):
    if request.method == "POST":
        username = request.POST.get('username')
        email = request.POST.get('email')
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')
        role = 'user'  # default role

        # Password match check
        if password1 != password2:
            messages.error(request, "Passwords do not match.")
            return redirect("register")

        # Check username length
        if len(username) < 4:
            messages.error(request, "Username must be at least 4 characters.")
            return redirect("register")

        # Check password strength
        if len(password1) < 8 or not re.search(r"[A-Za-z]", password1) or not re.search(r"\d", password1):
            messages.error(request, "Password must be at least 8 characters and contain letters and numbers.")
            return redirect("register")

        # Check for existing username/email
        if User.objects.filter(username=username).exists():
            messages.error(request, "Username already taken.")
            return redirect("register")
        if User.objects.filter(email=email).exists():
            messages.error(request, "Email already registered.")
            return redirect("register")

        # Create user
        user = User.objects.create_user(username=username, email=email, password=password1, role=role)
        messages.success(request, "Registration successful! You are now logged in.")
        login(request, user)  # auto-login
        return redirect("user_dashboard")

    return render(request, "register.html")


# Login
def login_view(request):
    if request.user.is_authenticated:
        if hasattr(request.user, "role") and request.user.role == "admin":
            return redirect("admin_dashboard")
        else:
            return redirect("user_dashboard")

    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            if hasattr(user, "role") and user.role == "admin":
                return redirect("admin_dashboard")
            else:
                return redirect("user_dashboard")
        else:
            messages.error(request, "Invalid username or password")  # keep this
            return redirect("login")

    return render(request, "login.html")


# Logout
# views.py

@login_required
def logout_view(request):
    # Consume any pending success/error messages before logging out
    storage = messages.get_messages(request)
    list(storage) 
    
    logout(request)
    messages.info(request, "You have been successfully logged out.")
    return redirect("home") # Redirects to an unauthenticated page


#contact
@login_required
def contact_support(request):
    return render(request, 'contact_support.html')

# Dashboards
@login_required
def admin_dashboard(request):
    # Only allow admin users
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied. Admins only.")
        return redirect("home")

    # Count total objects
    total_users = User.objects.filter(role='user').count()
    total_feedback = Feedback.objects.count()
    total_therapists = TherapistContact.objects.count()
    total_diaries = DiaryEntry.objects.count()

    context = {
        "total_users": total_users,
        "total_feedback": total_feedback,
        "total_therapists": total_therapists,
        "total_diaries": total_diaries,
    }

    return render(request, "admin_dashboard.html", context)

@login_required
def user_dashboard(request):
    # Last 5 diary entries
    recent_entries = DiaryEntry.objects.filter(user=request.user).order_by('-created_at')[:5]

    # Get last mood
    last_entry = recent_entries.first()  # newest entry
    last_mood = last_entry.mood if last_entry else None

    # Get mood-based feedback
    feedback_messages = Feedback.objects.filter(mood_category=last_mood) if last_mood else []

    # Therapist suggestions if user has 3 or more negative entries in last 7 days
    from django.utils import timezone
    from datetime import timedelta

    week_ago = timezone.now() - timedelta(days=7)
    negative_count = DiaryEntry.objects.filter(user=request.user, mood='negative', created_at__gte=week_ago).count()
    therapist_suggestions = TherapistContact.objects.all() if negative_count >= 3 else []

    context = {
        "recent_entries": recent_entries,
        "feedback_messages": feedback_messages,
        "therapist_suggestions": therapist_suggestions,
    }
    return render(request, "user_dashboard.html", context)

@login_required
def admin_users_list(request):
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied. Admins only.")
        return redirect("home")

    query = request.GET.get("q", "")

    if query:
        users = User.objects.filter(
            Q(username__icontains=query) | Q(email__icontains=query)
        )
    else:
        users = User.objects.all()

    return render(request, "admin_users_list.html", {"users": users})



@login_required
def diary_entries(request):
    entries = DiaryEntry.objects.filter(user=request.user).order_by('-created_at')

    # Filter by date
    date_str = request.GET.get('date')
    if date_str:
        entries = entries.filter(created_at__date=date_str)

    return render(request, "diary_entries.html", {"entries": entries})


@login_required
def add_diary_entry(request):
    """
    Handles both normal POST (redirect) and AJAX POST (JSON response)
    """
    if request.method == "POST":
        # Handle AJAX (JSON)
        if request.content_type == "application/json":
            data = json.loads(request.body)
            content = data.get("content", "").strip()
        else:
            content = request.POST.get("content", "").strip()

        if not content:
            if request.content_type == "application/json":
                return JsonResponse({"success": False, "error": "Diary entry cannot be empty!"})
            else:
                messages.error(request, "Diary entry cannot be empty!")
                return redirect("add_diary_entry")

        # Determine mood
        if len(content.split()) <= 2:
            mood = "neutral"
        else:
            classifier = get_sentiment_analyzer()
            result = classifier(content[:512])[0]
            label = result['label'].lower()
            score = result['score']
            mood = "neutral"
            if score >= 0.5:
                if "positive" in label:
                    mood = "positive"
                elif "negative" in label:
                    mood = "negative"

        # Pick feedback based on mood
        feedback_messages = Feedback.objects.filter(mood_category=mood)
        feedback_obj = random.choice(list(feedback_messages)) if feedback_messages.exists() else None
        feedback_text = feedback_obj.message if feedback_obj else None

        # Save diary entry with feedback
        new_entry = DiaryEntry.objects.create(
            user=request.user,
            content=content,
            mood=mood,
            feedback=feedback_obj
        )

        # AJAX response
        if request.content_type == "application/json":
            return JsonResponse({
                "success": True, 
                "entry_id": new_entry.id  # send the new entry's ID
            })
        # Normal POST: redirect based on role
        # Normal POST: redirect regular users to their dashboard
        return redirect("user_dashboard")
  

    # GET request: render form
    return render(request, "add_diary_entry.html")

                
@login_required
def view_diary_entry(request, entry_id):
    entry = get_object_or_404(DiaryEntry, id=entry_id, user=request.user)
    feedback_message = entry.feedback.message if entry.feedback else None

    # Get the 3 entries **up to this one, ordered by created_at descending**
    last_3_entries = list(DiaryEntry.objects.filter(
        user=request.user,
        created_at__lte=entry.created_at  # only entries before or at this one
    ).order_by('-created_at')[:3])

    # Check if this entry is the 3rd consecutive negative
    seek_help = False
    therapists = []
    if len(last_3_entries) == 3 and all(e.mood == 'negative' for e in last_3_entries) and last_3_entries[0].id == entry.id:
        seek_help = True
        therapists = TherapistContact.objects.all()[:3]  # show up to 3

    context = {
        "entry": entry,
        "feedback_message": feedback_message,
        "seek_help": seek_help,
        "therapists": therapists,
    }
    return render(request, "view_diary_entry.html", context)


    

# Delete a diary entry
@login_required
def delete_diary_entry(request, entry_id):
    entry = get_object_or_404(DiaryEntry, id=entry_id, user=request.user)
    entry.delete()
    # No message displayed
    return redirect("diary_entries")








def reset_password(request):
    # Clear previous messages
    storage = messages.get_messages(request)
    storage.used = True

    if request.method == "POST":
        username = request.POST.get("username")
        new_password1 = request.POST.get("password1")
        new_password2 = request.POST.get("password2")

        # Check passwords match
        if new_password1 != new_password2:
            messages.error(request, "Passwords do not match.")
            return redirect("reset_password")

        # Check password strength
        if len(new_password1) < 8 or not re.search(r"[A-Za-z]", new_password1) or not re.search(r"\d", new_password1):
            messages.error(request, "Password must be at least 8 characters and contain letters and numbers.")
            return redirect("reset_password")

        try:
            user = User.objects.get(username=username)
            user.set_password(new_password1)
            user.save()
            messages.success(request, "Password reset successful! You can now log in.")
            return redirect("login")
        except User.DoesNotExist:
            messages.error(request, "Username not found.")
            return redirect("reset_password")

    return render(request, "reset_password.html")


# feedback admin
@login_required
def manage_feedback(request):
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied. Admins only.")
        return redirect("home")

    # Mood filter (optional)
    mood = request.GET.get("mood")
    if mood:
        feedback_messages = Feedback.objects.filter(mood_category=mood).order_by('-id')
    else:
        # Default: group by mood then newest
        feedback_messages = Feedback.objects.all().order_by('mood_category', '-id')

    context = {
        "feedback_messages": feedback_messages,
        "selected_mood": mood,
    }
    return render(request, "manage_feedback.html", context)


@login_required
def add_feedback(request):
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied.")
        return redirect("home")

    if request.method == "POST":
        mood = request.POST.get("mood")
        message = request.POST.get("message")
        if mood and message:
            Feedback.objects.create(mood_category=mood, message=message)
            messages.success(request, "Feedback added successfully.")
            return redirect("manage_feedback")
        else:
            messages.error(request, "All fields are required.")

    return render(request, "feedback_form.html", {"action": "Add"})

@login_required
def edit_feedback(request, feedback_id):
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied.")
        return redirect("home")

    feedback = get_object_or_404(Feedback, id=feedback_id)

    if request.method == "POST":
        mood = request.POST.get("mood")
        message = request.POST.get("message")
        if mood and message:
            feedback.mood_category = mood
            feedback.message = message
            feedback.save()
            messages.success(request, "Feedback updated successfully.")
            return redirect("manage_feedback")
        else:
            messages.error(request, "All fields are required.")

    return render(request, "feedback_form.html", {"feedback": feedback, "action": "Edit"})

@login_required
def delete_feedback(request, feedback_id):
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied.")
        return redirect("home")

    feedback = get_object_or_404(Feedback, id=feedback_id)
    feedback.delete()
    messages.success(request, "Feedback deleted successfully.")
    return redirect("manage_feedback")


def feedback_form(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        email = request.POST.get('email')
        message = request.POST.get('message')
        context = {'success': True}
        return render(request, 'feedback_form.html', context)
    return render(request, 'feedback_form.html')



def feedback_view(request):
    return render(request, 'feedback_form.html')

# userside
@login_required
def user_feedback(request):
    # Get the latest diary entry for this user
    latest_entry = DiaryEntry.objects.filter(user=request.user).order_by('-created_at').first()
    
    if latest_entry:
        mood = latest_entry.mood
    else:
        mood = 'neutral'

    # Get all feedback messages for this mood
    feedback_list = Feedback.objects.filter(mood_category=mood)

    # Pick up to 3 random suggestions
    suggestions = random.sample(list(feedback_list), min(3, feedback_list.count())) if feedback_list.exists() else []

    # Optional: pick one random quote from the suggestions
    quote = random.choice(suggestions).message if suggestions else None

    # Emoji mapping
    mood_emoji = {
        'positive': '😃',
        'neutral': '😐',
        'negative': '😞',
    }

    # Check last 3 consecutive entries for negative mood
    last_3_entries = DiaryEntry.objects.filter(user=request.user).order_by('-created_at')[:3]
    seek_help = False
    if len(last_3_entries) == 3 and all(entry.mood == 'negative' for entry in last_3_entries):
        seek_help = True
        # Optional: get some therapist contact(s)
        therapists = TherapistContact.objects.all()[:3]  # show up to 3

    context = {
        'mood': mood,
        'emoji': mood_emoji.get(mood, '😐'),
        'suggestions': suggestions,
        'quote': quote,
        'seek_help': seek_help,
        'therapists': therapists if seek_help else [],
    }

    return render(request, 'user_feedback.html', context)




@login_required
def user_mood_summary(request):
    user = request.user

    # Get month/year from GET params, default to current month
    month = int(request.GET.get('month', timezone.now().month))
    year = int(request.GET.get('year', timezone.now().year))

    # First and last day of the month
    first_day = date(year, month, 1)
    last_day = date(year, month, calendar.monthrange(year, month)[1])

    # Filter diary entries for this month
    month_entries = DiaryEntry.objects.filter(
        user=user,
        created_at__date__gte=first_day,
        created_at__date__lte=last_day
    ).order_by('created_at')

    # Count total entries
    total_entries = month_entries.count()

    # Count mood occurrences
    positive_count = month_entries.filter(mood='positive').count()
    neutral_count = month_entries.filter(mood='neutral').count()
    negative_count = month_entries.filter(mood='negative').count()

    # Insight
    if total_entries == 0:
        mood_insight = "No entries this month. Start journaling to track your mood!"
    elif negative_count > total_entries / 2:
        mood_insight = "You've had a few low days this month. Try some self-care 💛"
    elif positive_count > total_entries / 2:
        mood_insight = "You’ve been feeling great this month! Keep up the good energy 🌞"
    else:
        mood_insight = "Your moods are balanced this month. Keep journaling 🧘"

    # Previous/next month links
    prev_month = first_day - timedelta(days=1)
    next_month = last_day + timedelta(days=1)

    # Last 5 entries for display
    recent_entries = month_entries.order_by('-created_at')[:5]

    # Pass month name to template
    month_name = first_day.strftime("%B")  # Example: "September"

    context = {
        'month': month,
        'year': year,
        'month_name': month_name,
        'total_entries': total_entries,
        'positive_count': positive_count,
        'neutral_count': neutral_count,
        'negative_count': negative_count,
        'mood_insight': mood_insight,
        'prev_month': {'month': prev_month.month, 'year': prev_month.year},
        'next_month': {'month': next_month.month, 'year': next_month.year},
        'recent_entries': recent_entries,
        'mood_data': json.dumps({
            'positive': positive_count,
            'neutral': neutral_count,
            'negative': negative_count
        }),
    }
    return render(request, 'user_mood_summary.html', context)


#ADMIN MOOD SUMMARY
def admin_mood_summary(request):
    user_id = request.GET.get('user_id')
    month = int(request.GET.get('month', datetime.now().month))
    year = int(request.GET.get('year', datetime.now().year))

    all_users = User.objects.exclude(is_staff=True)
    target_user = None
    positive_count = neutral_count = negative_count = 0
    mood_insight = ''
    month_name = calendar.month_name[month]

    # prepare month tuples for dropdown
    months = [(i, calendar.month_name[i]) for i in range(1, 13)]
    years = [year for year in range(datetime.now().year - 5, datetime.now().year + 1)]

    if user_id:
        try:
            target_user = User.objects.get(id=user_id)
            entries = DiaryEntry.objects.filter(
                user=target_user,
                created_at__year=year,
                created_at__month=month
            )
            positive_count = entries.filter(mood='positive').count()
            neutral_count = entries.filter(mood='neutral').count()
            negative_count = entries.filter(mood='negative').count()

            total = positive_count + neutral_count + negative_count
            if total > 0:
                mood_insight = f"Positive: {positive_count/total*100:.1f}%, Neutral: {neutral_count/total*100:.1f}%, Negative: {negative_count/total*100:.1f}%"
            else:
                mood_insight = "No entries for this month."
        except User.DoesNotExist:
            target_user = None

    context = {
        'all_users': all_users,
        'target_user': target_user,
        'positive_count': positive_count,
        'neutral_count': neutral_count,
        'negative_count': negative_count,
        'mood_insight': mood_insight,
        'month': month,
        'month_name': month_name,
        'months': months,
        'year': year,
        'years': years
    }

    return render(request, 'admin_mood_summary.html', context)


#admin therapist
@login_required
def manage_therapists(request):
    # Only admins allowed
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied. Admins only.")
        return redirect("home")

    # Get all contacts
    contacts = TherapistContact.objects.all().order_by('name')
    return render(request, "manage_therapists.html", {"contacts": contacts})


@login_required
def add_therapist(request):
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied.")
        return redirect("home")

    if request.method == "POST":
        name = request.POST.get("name").strip()
        contact_info = request.POST.get("contact_info").strip()
        location = request.POST.get("location", "").strip()

        if not name or not contact_info:
            messages.error(request, "Name and Contact Info are required.")
            return redirect("add_therapist")

        TherapistContact.objects.create(
            name=name,
            contact_info=contact_info,
            location=location
        )
        messages.success(request, "Therapist contact added successfully.")
        return redirect("manage_therapists")

    return render(request, "therapist_form.html", {"action": "Add"})


@login_required
def edit_therapist(request, therapist_id):
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied.")
        return redirect("home")

    therapist = get_object_or_404(TherapistContact, id=therapist_id)

    if request.method == "POST":
        name = request.POST.get("name").strip()
        contact_info = request.POST.get("contact_info").strip()
        location = request.POST.get("location", "").strip()

        if not name or not contact_info:
            messages.error(request, "Name and Contact Info are required.")
            return redirect(reverse("edit_therapist", args=[therapist.id]))

        therapist.name = name
        therapist.contact_info = contact_info
        therapist.location = location
        therapist.save()

        messages.success(request, "Therapist contact updated successfully.")
        return redirect("manage_therapists")

    return render(request, "therapist_form.html", {"therapist": therapist, "action": "Edit"})


@login_required
def delete_therapist(request, therapist_id):
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied.")
        return redirect("home")

    therapist = get_object_or_404(TherapistContact, id=therapist_id)
    therapist.delete()
    messages.success(request, "Therapist contact deleted successfully.")
    return redirect("manage_therapists")


#user therapist
@login_required
def user_therapist_contacts(request):
    contacts = TherapistContact.objects.all()
    return render(request, "user_therapist_contacts.html", {"contacts": contacts})


#streak
@login_required
def diary_calendar(request):
    user = request.user
    today = date.today()

    # Month/year selection
    year = int(request.GET.get("year", today.year))
    month = int(request.GET.get("month", today.month))

    cal = calendar.Calendar(firstweekday=6)  # Sunday start

    # Fetch diary entries for selected month
    entries = DiaryEntry.objects.filter(
        user=user,
        created_at__year=year,
        created_at__month=month
    )
    entry_map = {e.created_at.date(): e.mood for e in entries}
    entry_id_map = {e.created_at.date(): e.id for e in entries}

    # Build calendar grid
    month_days = cal.monthdatescalendar(year, month)
    calendar_data = []
    for week in month_days:
        week_data = []
        for day in week:
            if day.month == month:
                week_data.append({
                    "date": day,
                    "is_current_month": True,
                    "has_entry": day in entry_map,
                    "mood": entry_map.get(day, ""),
                    "is_today": day == today,
                    "entry_id": entry_id_map.get(day)
                })
            else:
                week_data.append({"date": day, "is_current_month": False})
        calendar_data.append(week_data)

    # Unique entry dates in ascending order
    all_dates = DiaryEntry.objects.filter(user=user).dates('created_at', 'day')

# Reverse to have newest first
    all_entries = list(reversed(all_dates))

    streak = 0
    prev_date = today

    for entry_date in all_entries:
    # check if today counts
        if streak == 0 and entry_date == prev_date:
            streak += 1
    # check consecutive days
        elif (prev_date - entry_date).days == 1:
            streak += 1
        else:
            break
        prev_date = entry_date



    # Month/year dropdown lists
    months = list(enumerate(calendar.month_name))[1:]
    years = [y for y in range(today.year - 2, today.year + 3)]

    context = {
        "calendar": calendar_data,
        "month": month,
        "year": year,
        "months": months,
        "years": years,
        "streak_count": streak,
    }
    return render(request, "diary_calendar.html", context)

def about_page(request):
    return render(request, 'about.html')


# views.py

# ... (import statements at the top)
from journal.models import UserReport # <-- ENSURE THIS IS IMPORTED

# User Submission for Site Feedback/Complaints
@login_required
def submit_report(request):
    if request.method == "POST":
        # ... (get report data: report_type, subject, message) ...
        report_type = request.POST.get('report_type')
        subject = request.POST.get('subject')
        message = request.POST.get('message')

        if subject and message:
            # Create the report
            # ... (UserReport.objects.create logic) ...
            
            messages.success(request, "Thank you! Your report has been submitted to the admin team.")
            
            # The user is authenticated here, so redirect to the secure page.
            # If they log out afterward, the message may still briefly persist in the session, 
            # but this is the correct secure redirection.
            return redirect("user_dashboard")
        else:
            messages.error(request, "Subject and Message fields are required.")
            # Fall back to GET request handler if POST fails validation
            return redirect("submit_report") 
    
    # GET Request: Renders the form
    return render(request, "report_form.html")


#admin report see


@login_required
def manage_reports(request):
    # Only allow admin users
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied. Admins only.")
        return redirect("home")

    # Handle marking a report as resolved
    if request.method == "POST":
        report_id = request.POST.get('resolve_id')
        if report_id:
            report = get_object_or_404(UserReport, id=report_id)
            report.is_resolved = True
            report.save()
            messages.success(request, f"Report {report_id} marked as resolved.")
            return redirect("manage_reports")

    # Get reports: show unresolved first, then resolved
    reports = UserReport.objects.all().order_by('is_resolved', '-submitted_at')

    context = {
        "reports": reports,
        "total_unresolved": UserReport.objects.filter(is_resolved=False).count(),
    }
    return render(request, "manage_reports.html", context)