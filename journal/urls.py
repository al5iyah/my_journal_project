from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('contact-support/', views.contact_support, name='contact_support'),
    path('about/', views.about_page, name='about'),
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    
    # Admin mood summary
   # All users listing page
    path('dashboard/mood-summary/', views.admin_mood_summary, name='admin_mood_summary'),


    # Feedback management
    path('dashboard/feedback/', views.manage_feedback, name='manage_feedback'),
    path('dashboardfeedback/add/', views.add_feedback, name='add_feedback'),
    path('dashboard/feedback/edit/<int:feedback_id>/', views.edit_feedback, name='edit_feedback'),
    path('dashboard/feedback/delete/<int:feedback_id>/', views.delete_feedback, name='delete_feedback'),
    path('dashboard/therapists/', views.manage_therapists, name='manage_therapists'),
    path('dashboard/therapists/add/', views.add_therapist, name='add_therapist'),
    path('dashboard/therapists/edit/<int:therapist_id>/', views.edit_therapist, name='edit_therapist'),
    path('dashboard/therapists/delete/<int:therapist_id>/', views.delete_therapist, name='delete_therapist'),

    path('user-dashboard/', views.user_dashboard, name='user_dashboard'),
    path('dashboard/users/', views.admin_users_list, name='admin_users_list'),
    
    # Diary paths
    path('diary/', views.diary_entries, name='diary_entries'),
    path('diary/add/', views.add_diary_entry, name='add_diary_entry'),
    path('diary/view/<int:entry_id>/', views.view_diary_entry, name='view_diary_entry'),
    path('diary/delete/<int:entry_id>/', views.delete_diary_entry, name='delete_diary_entry'),

    path('mood-summary/', views.user_mood_summary, name='mood_summary'),
    path('feedback/', views.feedback_view, name='feedback'),
    path('user-feedback/', views.user_feedback, name='user_feedback'),
    path("therapists/", views.user_therapist_contacts, name="user_therapist_contacts"),
    path('diary-calendar/', views.diary_calendar, name='diary_calendar'),
    path('submit-report/', views.submit_report, name='submit_report'),
    path('admin-reports/', views.manage_reports, name='manage_reports'),
    # Custom reset password (username + new password, no email)
    path('reset-password/', views.reset_password, name='reset_password'),
]

