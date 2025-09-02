"""URL configuration for POI application"""

from django.urls import path
from .views import (
    HealthCheckView,
    StatsView,
    POISearchView
)

app_name = 'poi'

urlpatterns = [
    # Health check endpoints
    path('health/', HealthCheckView.as_view(), name='health'),
    
    # API endpoints
    path('api/stats/', StatsView.as_view(), name='stats'),
    path('api/search/', POISearchView.as_view(), name='search'),
]