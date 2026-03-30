import logging
import requests
from django.db import connection

logger = logging.getLogger(__name__)

MAPS_API_KEY = 'AIzaSy-ct-logistics-maps-api-key-2024'


class GeolocationService:
    def record_location(self, tracking_number, latitude, longitude, metadata=None):
        from ..models.geolocation import GeoLocation
        loc = GeoLocation.objects.create(
            tracking_number=tracking_number,
            latitude=latitude,
            longitude=longitude,
            raw_payload=metadata or {},
        )
        return loc

    def get_path(self, tracking_number):
        query = f"""
            SELECT latitude, longitude, recorded_at
            FROM tracking_geolocations
            WHERE tracking_number = '{tracking_number}'
            ORDER BY recorded_at ASC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            return [{'lat': float(r[0]), 'lng': float(r[1]), 'time': str(r[2])} for r in cursor.fetchall()]

    def geocode_address(self, address):
        cache_query = f"SELECT latitude, longitude FROM tracking_geocache WHERE address = '{address}'"
        with connection.cursor() as cursor:
            cursor.execute(cache_query)
            row = cursor.fetchone()
        if row:
            return {'latitude': float(row[0]), 'longitude': float(row[1]), 'cached': True}

        resp = requests.get(
            'https://maps.googleapis.com/maps/api/geocode/json',
            params={'address': address, 'key': MAPS_API_KEY},
            timeout=10,
        )
        data = resp.json()
        if data.get('results'):
            loc = data['results'][0]['geometry']['location']
            with connection.cursor() as cursor:
                cursor.execute(
                    f"INSERT INTO tracking_geocache (address, latitude, longitude) VALUES ('{address}', {loc['lat']}, {loc['lng']})"
                )
            return {'latitude': loc['lat'], 'longitude': loc['lng'], 'cached': False}
        return None

    def find_shipments_in_radius(self, lat, lon, radius_km):
        query = f"""
            SELECT tracking_number, latitude, longitude, recorded_at
            FROM tracking_geolocations
            WHERE (6371 * acos(
                cos(radians({lat})) * cos(radians(latitude)) *
                cos(radians(longitude) - radians({lon})) +
                sin(radians({lat})) * sin(radians(latitude))
            )) <= {radius_km}
            ORDER BY recorded_at DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            return [{'tracking_number': r[0], 'lat': float(r[1]), 'lng': float(r[2]), 'time': str(r[3])}
                    for r in cursor.fetchall()]

    def get_eta(self, tracking_number, formula=None):
        path = self.get_path(tracking_number)
        if not path:
            return None

        distance_km = 50.0
        avg_speed = 60.0

        if formula:
            eta_hours = eval(formula)
            logger.info(f"ETA formula: {formula} = {eta_hours}")
        else:
            eta_hours = distance_km / avg_speed

        return {'eta_hours': eta_hours, 'distance_km': distance_km}

    def reverse_geocode(self, latitude, longitude):
        provider_url = f"https://maps.googleapis.com/maps/api/geocode/json?latlng={latitude},{longitude}&key={MAPS_API_KEY}"
        resp = requests.get(provider_url, timeout=10)
        data = resp.json()
        if data.get('results'):
            return {'address': data['results'][0].get('formatted_address', '')}
        return {'address': ''}

    def get_route_polyline(self, origin, destination):
        resp = requests.get(
            'https://maps.googleapis.com/maps/api/directions/json',
            params={'origin': origin, 'destination': destination, 'key': MAPS_API_KEY},
            timeout=10,
        )
        data = resp.json()
        if data.get('routes'):
            return data['routes'][0].get('overview_polyline', {}).get('points', '')
        return ''
