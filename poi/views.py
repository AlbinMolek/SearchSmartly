"""POI views with health checks and API endpoints"""

from django.http import JsonResponse
from django.views import View
from django.db import connection
from django.db.models import Count, Avg, Q
import time

from .models import PointOfInterest


class HealthCheckView(View):
    """Health check endpoint"""
    
    def get(self, request):
        """Check system health"""
        health_status = {
            'status': 'healthy',
            'timestamp': time.time(),
            'checks': {}
        }
        
        # Check database
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            health_status['checks']['database'] = {
                'status': 'healthy',
                'response_time': 0
            }
        except Exception as e:
            health_status['status'] = 'unhealthy'
            health_status['checks']['database'] = {
                'status': 'unhealthy',
                'error': str(e)
            }
        
        
        # Get metrics
        try:
            total_ratings = sum(poi.rating_count for poi in PointOfInterest.objects.all())
            health_status['metrics'] = {
                'total_pois': PointOfInterest.objects.count(),
                'total_ratings': total_ratings,
            }
        except Exception as e:
            health_status['metrics'] = {
                'error': str(e)
            }
        
        status_code = 200 if health_status['status'] == 'healthy' else 503
        return JsonResponse(health_status, status=status_code)




class StatsView(View):
    """POI statistics"""
    
    def get(self, request):
        """Get statistics"""
        
        # Calculate stats
        pois = PointOfInterest.objects.all()
        total_ratings = sum(poi.rating_count for poi in pois)
        
        # Get average ratings by category
        category_stats = {}
        for poi in pois:
            if poi.category not in category_stats:
                category_stats[poi.category] = {'total_rating': 0, 'count': 0, 'poi_count': 0}
            category_stats[poi.category]['poi_count'] += 1
            if poi.avg_rating > 0:
                category_stats[poi.category]['total_rating'] += poi.avg_rating
                category_stats[poi.category]['count'] += 1
        
        avg_ratings_by_category = []
        for category, data in category_stats.items():
            avg_rating = data['total_rating'] / data['count'] if data['count'] > 0 else 0
            avg_ratings_by_category.append({
                'category': category,
                'avg_rating': round(avg_rating, 2),
                'count': data['poi_count']
            })
        avg_ratings_by_category.sort(key=lambda x: x['avg_rating'], reverse=True)
        
        # Get top POIs
        top_rated_pois = [
            {
                'external_id': poi.external_id,
                'name': poi.name,
                'category': poi.category,
                'avg_rating': poi.avg_rating,
                'rating_count': poi.rating_count
            }
            for poi in pois if poi.rating_count >= 3
        ]
        top_rated_pois.sort(key=lambda x: x['avg_rating'], reverse=True)
        top_rated_pois = top_rated_pois[:10]
        
        stats = {
            'total_pois': len(pois),
            'total_ratings': total_ratings,
            'categories': [
                {'category': category, 'count': data['poi_count']}
                for category, data in sorted(category_stats.items(), key=lambda x: x[1]['poi_count'], reverse=True)
            ],
            'average_ratings_by_category': avg_ratings_by_category,
            'top_rated_pois': top_rated_pois
        }
        
        return JsonResponse(stats)


class POISearchView(View):
    """POI search endpoint"""
    
    def get(self, request):
        """Search POIs"""
        
        # Get parameters
        query = request.GET.get('q', '')
        category = request.GET.get('category', '')
        min_rating = request.GET.get('min_rating', '')
        max_results = int(request.GET.get('max_results', 100))
        
        # Build search query
        queryset = PointOfInterest.objects.all()
        
        if query:
            # Try exact internal_id match
            if query.isdigit():
                internal_id_match = queryset.filter(internal_id=int(query))
                if internal_id_match.exists():
                    # Found exact match
                    queryset = internal_id_match
                else:
                    # Try partial search
                    queryset = queryset.filter(
                        Q(name__icontains=query) |
                        Q(external_id__icontains=query) |
                        Q(description__icontains=query)
                    )
            else:
                # Check exact external_id, then partial
                exact_external = queryset.filter(external_id__iexact=query)
                if exact_external.exists():
                    queryset = exact_external
                else:
                    queryset = queryset.filter(
                        Q(name__icontains=query) |
                        Q(external_id__icontains=query) |
                        Q(description__icontains=query)
                    )
        
        if category:
            queryset = queryset.filter(category=category)
        
        # Convert to list for filtering
        pois = list(queryset)
        
        if min_rating:
            try:
                min_rating = float(min_rating)
                pois = [poi for poi in pois if poi.avg_rating >= min_rating]
            except ValueError:
                pass
        
        # Apply limit
        pois = pois[:max_results]
        
        # Format response
        results = []
        for poi in pois:
            results.append({
                'internal_id': poi.internal_id,
                'external_id': poi.external_id,
                'name': poi.name,
                'category': poi.category,
                'latitude': float(poi.latitude),
                'longitude': float(poi.longitude),
                'avg_rating': poi.avg_rating,
                'rating_count': poi.rating_count,
                'description': poi.description
            })
        
        return JsonResponse({
            'count': len(results),
            'results': results
        })
