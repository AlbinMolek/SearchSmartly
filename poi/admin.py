from django.contrib import admin
from .models import PointOfInterest


@admin.register(PointOfInterest)
class PointOfInterestAdmin(admin.ModelAdmin):
    list_display = (
        'internal_id',
        'name',
        'external_id',
        'category',
        'get_avg_rating',
        'get_rating_count',
        'created_at'
    )
    
    list_filter = ('category', 'created_at')
    
    search_fields = (
        '=internal_id',
        '=external_id',
        'name',
        'category',
    )
    
    readonly_fields = ('internal_id', 'created_at', 'updated_at', 'get_avg_rating', 'rating_count')
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('internal_id', 'external_id', 'name', 'category')
        }),
        ('Location', {
            'fields': ('latitude', 'longitude')
        }),
        ('Additional Details', {
            'fields': ('description', 'rating_list', 'get_avg_rating')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def get_avg_rating(self, obj):
        return obj.avg_rating
    get_avg_rating.short_description = 'Avg. Rating'
    
    def get_rating_count(self, obj):
        return obj.rating_count
    get_rating_count.short_description = 'Rating Count'
