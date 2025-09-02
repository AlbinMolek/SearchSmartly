from django.db import models
import json


class PointOfInterest(models.Model):
    CATEGORY_CHOICES = [
        ('restaurant', 'Restaurant'),
        ('hotel', 'Hotel'),
        ('museum', 'Museum'),
        ('park', 'Park'),
        ('shopping', 'Shopping'),
        ('attraction', 'Attraction'),
        ('other', 'Other'),
    ]
    
    internal_id = models.AutoField(primary_key=True)
    external_id = models.CharField(max_length=255, unique=True, db_index=True)
    name = models.CharField(max_length=255)
    latitude = models.DecimalField(max_digits=10, decimal_places=7)
    longitude = models.DecimalField(max_digits=10, decimal_places=7)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, db_index=True)
    description = models.TextField(blank=True, null=True)
    rating_list = models.TextField(
        blank=True, null=True,
        help_text="JSON array of rating values, e.g., [3.0, 4.0, 5.0, 2.0]"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Point of Interest"
        verbose_name_plural = "Points of Interest"
        ordering = ['name']
    
    def __str__(self):
        return f"{self.name} ({self.external_id})"
    
    def _parse_ratings(self):
        """Parse rating_list JSON"""
        if not self.rating_list:
            return []
        try:
            return json.loads(self.rating_list) if isinstance(self.rating_list, str) else self.rating_list
        except (json.JSONDecodeError, ValueError, TypeError):
            return []
    
    @property
    def avg_rating(self):
        ratings = self._parse_ratings()
        if ratings:
            return round(sum(float(r) for r in ratings) / len(ratings), 2)
        return 0.0
    
    @property
    def rating_count(self):
        return len(self._parse_ratings())
    
    def get_ratings(self):
        """Get ratings list"""
        return self._parse_ratings()
    
    def set_ratings(self, ratings_list):
        """Set ratings list"""
        if ratings_list:
            self.rating_list = json.dumps(ratings_list)
        else:
            self.rating_list = None


