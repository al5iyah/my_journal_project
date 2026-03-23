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
from journal.models import UserReport





sentiment_analyzer = None


def get_sentiment_analyzer():
    """Load emotion-focused RoBERTa model once"""
    global sentiment_analyzer
    if sentiment_analyzer is None:
        from transformers import pipeline
        sentiment_analyzer = pipeline(
            "text-classification",
            model="j-hartmann/emotion-english-distilroberta-base",
            top_k=None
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

        
        if password1 != password2:
            messages.error(request, "Passwords do not match.")
            return redirect("register")

        # Check username length
        if len(username) < 4:
            messages.error(request, "Username must be at least 4 characters.")
            return redirect("register")

        
        if len(password1) < 8 or not re.search(r"[A-Za-z]", password1) or not re.search(r"\d", password1):
            messages.error(request, "Password must be at least 8 characters and contain letters and numbers.")
            return redirect("register")

        
        if User.objects.filter(username=username).exists():
            messages.error(request, "Username already taken.")
            return redirect("register")
        if User.objects.filter(email=email).exists():
            messages.error(request, "Email already registered.")
            return redirect("register")

        # Create user
        user = User.objects.create_user(username=username, email=email, password=password1, role=role)
        messages.success(request, "Registration successful! You are now logged in.")
        login(request, user)  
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
            messages.error(request, "Invalid username or password")
            return redirect("login")

    return render(request, "login.html")



# Logout


@login_required
def logout_view(request):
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

    from django.utils import timezone
    from datetime import timedelta

    week_ago = timezone.now() - timedelta(days=7)
    gloomy_count = DiaryEntry.objects.filter(user=request.user, mood='gloomy', created_at__gte=week_ago).count()
    therapist_suggestions = TherapistContact.objects.all() if gloomy_count >= 3 else []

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
    if request.method == "POST":
        
        if request.content_type == "application/json":
            data = json.loads(request.body)
            content = data.get("content", "").strip()
        else:
            content = request.POST.get("content", "").strip()

       
        if not content:
            if request.content_type == "application/json":
                return JsonResponse({"success": False, "error": "Diary entry cannot be empty!"})
            messages.error(request, "Diary entry cannot be empty!")
            return redirect("add_diary_entry")

        try:
            text_lower = content.lower()
            words = text_lower.split()
            mood = None # Initialize mood

            gloomy_keywords = [
                "depressed", "anxious", "exhausted", "disconnected", "bothering me",
                "spiraling", "forced", "difficult", "lonely", "awful", "terrible",
                "worst day", "crying", "cried", "frustrated", "overwhelmed",
                "not okay", "feeling down", "empty", "hollow", "dread", "guilty"
            ]
            if any(phrase in text_lower for phrase in gloomy_keywords):
                mood = "gloomy"

            if not mood:
                happy_keywords = [
                    "happy", "great", "wonderful", "amazing", "fantastic", "excited",
                    "loved it", "best day", "so much fun", "laughed so much",
                    "thankful", "grateful", "proud", "hopeful", "inspired"
                ]
                if any(phrase in text_lower for phrase in happy_keywords):
                    mood = "happy"

            if not mood:
                neutral_keywords = [
                    "normal day", "average, routine day", "just... okay", "neutral days",
                    "normal, quiet day", "no big highs or lows", "calm, peaceful day",
                    "simple, ordinary day", "ordinary day", "average day",
                    "peaceful day", "calm day", "boring day", "nothing special",
                    "as usual", "uneventful", "just another day", "routine",
                    "not sad", "not happy", "neither happy nor sad", "don't feel happy",
                    "don't feel sad", "not particularly happy", "not particularly sad"
                ]
                if any(phrase in text_lower for phrase in neutral_keywords):
                    mood = "normal"

            if not mood:
                if (("okay" in words) or ("fine" in words)) and len(words) <= 5:
                    mood = "normal"
                elif (("happy" in words) or ("great" in words)) and len(words) <= 5:
                     mood = "happy"
                elif (("sad" in words) or ("angry" in words)) and len(words) <= 5:
                    mood = "gloomy"

            if not mood:
                classifier = get_sentiment_analyzer()
                sentences = re.split(r'[.!?—]', content)
                sentences = [s.strip() for s in sentences if len(s.strip()) > 3]

                if not sentences:
                    mood = "normal" # Default if no sentences found
                else:
                    pos_scores, neg_scores = [], []
                    for sentence in sentences:
                        result = classifier(sentence)[0]
                        label = result['label'].upper()
                        score = result['score']

                        if label == "POSITIVE":
                            pos_scores.append(score)
                        elif label == "NEGATIVE":
                            neg_scores.append(score)

                    avg_pos = sum(pos_scores) / len(pos_scores) if pos_scores else 0
                    avg_neg = sum(neg_scores) / len(neg_scores) if neg_scores else 0
                    total_sentences = len(sentences)
                    neg_ratio = len(neg_scores) / total_sentences if total_sentences > 0 else 0

                   
                    if avg_neg >= 0.35 or neg_ratio >= 0.4:
                        mood = "gloomy"
                    elif avg_pos > (avg_neg + 0.3) and avg_pos >= 0.70:
                        mood = "happy"
                    else:
                        mood = "normal" # Catches mild-positive

                    print(f" MODEL USED → Avg_Pos={avg_pos:.2f}, Avg_Neg={avg_neg:.2f}, Neg_Ratio={neg_ratio:.2f} → {mood}")

            else:
                print(f" KEYWORD USED → {mood}")

        except Exception as e:
            print("⚠️ Sentiment detection error:", e)
            if mood is None:
                mood = "normal"

        
        feedback_messages = Feedback.objects.filter(mood_category=mood)
        feedback_obj = random.choice(list(feedback_messages)) if feedback_messages.exists() else None

        new_entry = DiaryEntry.objects.create(
            user=request.user,
            content=content,
            mood=mood,
            feedback=feedback_obj
        )

        if request.content_type == "application/json":
            return JsonResponse({"success": True, "entry_id": new_entry.id})
        return redirect("user_dashboard")

    return render(request, "add_diary_entry.html")

                
@login_required
def view_diary_entry(request, entry_id):
    entry = get_object_or_404(DiaryEntry, id=entry_id, user=request.user)
    feedback_message = entry.feedback.message if entry.feedback else None

    last_8_entries = list(DiaryEntry.objects.filter(
        user=request.user,
        created_at__lte=entry.created_at 
    ).order_by('-created_at')[:8])

    
    seek_help = False
    therapists = []
    if len(last_8_entries) == 8 and all(e.mood == 'gloomy' for e in last_8_entries) and last_8_entries[0].id == entry.id:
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




def add_feedback(request):
    if request.method == 'POST':
        mood = request.POST.get('mood_category')
        ftype = request.POST.get('type')

       
        message = ''
        music_link = video_link = game_link = ''

        if ftype == 'text':
            message = request.POST.get('message_text', '')
        elif ftype == 'music':
            message = request.POST.get('message_music', '')
            music_link = request.POST.get('music_link', '')
        elif ftype == 'video':
            message = request.POST.get('message_video', '')
            video_link = request.POST.get('video_link', '')
        elif ftype == 'game':
            message = request.POST.get('message_game', '')
            game_link = request.POST.get('game_link', '')

        feedback = Feedback(
            mood_category=mood,
            type=ftype,
            message=message,         # now message is always saved
            music_link=music_link,
            video_link=video_link,
            game_link=game_link
        )

        try:
            feedback.clean()  # validates exactly one field is filled
            feedback.save()
            messages.success(request, "Feedback added successfully!")
            return redirect('manage_feedback')
        except ValidationError as e:
            messages.error(request, e.message)
            return render(request, 'feedback_form.html', {'action': 'Add', 'feedback': feedback})

    return render(request, 'feedback_form.html', {'action': 'Add'})


@login_required
def edit_feedback(request, feedback_id):
    if not hasattr(request.user, "role") or request.user.role != "admin":
        messages.error(request, "Access denied.")
        return redirect("home")

    feedback = get_object_or_404(Feedback, id=feedback_id)

    if request.method == "POST":
        mood = request.POST.get("mood_category")
        ftype = request.POST.get("type")

        message = ''
        music_link = video_link = game_link = ''

        if ftype == 'text':
            message = request.POST.get('message_text', '')
        elif ftype == 'music':
            message = request.POST.get('message_music', '')
            music_link = request.POST.get('music_link', '')
        elif ftype == 'video':
            message = request.POST.get('message_video', '')
            video_link = request.POST.get('video_link', '')
        elif ftype == 'game':
            message = request.POST.get('message_game', '')
            game_link = request.POST.get('game_link', '')

        feedback.mood_category = mood
        feedback.type = ftype
        feedback.message = message
        feedback.music_link = music_link
        feedback.video_link = video_link
        feedback.game_link = game_link

        try:
            feedback.clean()
            feedback.save()
            messages.success(request, "Feedback updated successfully.")
            return redirect("manage_feedback")
        except ValidationError as e:
            messages.error(request, e.message)

    # 🧠 New section: pre-fill only the relevant fields
    initial_fields = {
        "message_text": feedback.message if feedback.type == "text" else "",
        "message_music": feedback.message if feedback.type == "music" else "",
        "music_link": feedback.music_link if feedback.type == "music" else "",
        "message_video": feedback.message if feedback.type == "video" else "",
        "video_link": feedback.video_link if feedback.type == "video" else "",
        "message_game": feedback.message if feedback.type == "game" else "",
        "game_link": feedback.game_link if feedback.type == "game" else "",
    }

    return render(request, "feedback_form.html", {
        "feedback": feedback,
        "action": "Edit",
        **initial_fields
    })



        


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
        mood ='normal'

    # Get all feedback messages for this mood
    feedback_list = Feedback.objects.filter(mood_category=mood)

    # Pick up to 3 random suggestions
    suggestions = random.sample(list(feedback_list), min(3, feedback_list.count())) if feedback_list.exists() else []

    quote = random.choice(suggestions).message if suggestions else None

    mood_emoji = {
        'happy': '😃',
        'normal': '😐',
        'gloomy': '😞',
    }

    
    last_8_entries = DiaryEntry.objects.filter(user=request.user).order_by('-created_at')[:8]
    seek_help = False
    if len(last_8_entries) == 8 and all(entry.mood == 'gloomy' for entry in last_8_entries):
        seek_help = True
        
        therapists = TherapistContact.objects.all()[:3]  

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

    
    month = int(request.GET.get('month', timezone.now().month))
    year = int(request.GET.get('year', timezone.now().year))

    
    first_day = date(year, month, 1)
    last_day = date(year, month, calendar.monthrange(year, month)[1])

    
    month_entries = DiaryEntry.objects.filter(
        user=user,
        created_at__date__gte=first_day,
        created_at__date__lte=last_day
    ).order_by('created_at')

    # Count total entries
    total_entries = month_entries.count()

    # Count mood occurrences
    happy_count = month_entries.filter(mood='happy').count()
    normal_count = month_entries.filter(mood='normal').count()
    gloomy_count = month_entries.filter(mood='gloomy').count()

    # Insight
    if total_entries == 0:
        mood_insight = "No entries this month. Start journaling to track your mood!"
    elif gloomy_count > total_entries / 2:
        mood_insight = "You've had a few low days this month. Try some self-care 💛"
    elif happy_count > total_entries / 2:
        mood_insight = "You’ve been feeling great this month! Keep up the good energy 🌞"
    else:
        mood_insight = "Your moods are balanced this month. Keep journaling 🧘"

    # Previous/next month links
    prev_month = first_day - timedelta(days=1)
    next_month = last_day + timedelta(days=1)

    
    recent_entries = month_entries.order_by('-created_at')[:5]

    # Pass month name to template
    month_name = first_day.strftime("%B")  

    context = {
        'month': month,
        'year': year,
        'month_name': month_name,
        'total_entries': total_entries,
        'happy_count': happy_count,
        'normal_count': normal_count,
        'gloomy_count': gloomy_count,
        'mood_insight': mood_insight,
        'prev_month': {'month': prev_month.month, 'year': prev_month.year},
        'next_month': {'month': next_month.month, 'year': next_month.year},
        'recent_entries': recent_entries,
        'mood_data': json.dumps({
            'happy': happy_count,
            'normal': normal_count,
            'gloomy': gloomy_count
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
    happy_count = normal_count = gloomy_count = 0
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
            happy_count = entries.filter(mood='happy').count()
            normal_count = entries.filter(mood='normal').count()
            gloomy_count = entries.filter(mood='gloomy').count()

            total = happy_count + normal_count + gloomy_count
            if total > 0:
                mood_insight = f"Happy: {happy_count/total*100:.1f}%, Normal: {normal_count/total*100:.1f}%, Gloomy: {gloomy_count/total*100:.1f}%"
            else:
                mood_insight = "No entries for this month."
        except User.DoesNotExist:
            target_user = None

    context = {
        'all_users': all_users,
        'target_user': target_user,
        'happy_count': happy_count,
        'normal_count': normal_count,
        'gloomy_count': gloomy_count,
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

    
    all_dates = DiaryEntry.objects.filter(user=user).dates('created_at', 'day')


    all_entries = list(reversed(all_dates))

    streak = 0
    prev_date = today

    for entry_date in all_entries:
    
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


 

# User Submission for Site Feedback/Complaints
@login_required
def submit_report(request):
    if request.method == "POST":
        report_type = request.POST.get('report_type')
        subject = request.POST.get('subject')
        message = request.POST.get('message')

        if subject and message:
            UserReport.objects.create(
                user=request.user,
                report_type=report_type,
                subject=subject,
                message=message,
                submitted_at=timezone.now(),
                is_resolved=False
            )
           
            messages.success(request, "✅ Thank you! Your report has been submitted successfully.")
            return render(request, "report_form.html")  

        else:
            messages.error(request, "⚠️ Subject and Message fields are required.")
            return render(request, "report_form.html")

    return render(request, "report_form.html")


#admin report see


@login_required
def manage_reports(request):
    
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

    
    reports = UserReport.objects.all().order_by('is_resolved', '-submitted_at')

    context = {
        "reports": reports,
        "total_unresolved": UserReport.objects.filter(is_resolved=False).count(),
    }
    return render(request, "manage_reports.html", context)