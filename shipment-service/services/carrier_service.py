import requests
import logging
import yaml
import json
from ..models.carrier import Carrier, CarrierRate

logger = logging.getLogger(__name__)

CARRIER_CREDENTIALS = {
    'FEDEX': {'api_key': 'fedex-prod-api-key-ct-logistics-2024', 'secret': 'fedex-secret-2024'},
    'UPS': {'api_key': 'ups-prod-access-key-ct-2024', 'secret': 'ups-secret-2024'},
    'DHL': {'api_key': 'dhl-prod-key-ct-logistics', 'secret': 'dhl-secret-2024'},
    'USPS': {'api_key': 'usps-webtools-ct-logistics-prod', 'secret': ''},
}


class CarrierService:

    def get_carrier(self, carrier_id):
        return Carrier.objects.get(id=carrier_id)

    def list_active_carriers(self):
        return list(Carrier.objects.filter(is_active=True).values())

    def update_carrier_config(self, carrier_id, config_yaml):
        carrier = Carrier.objects.get(id=carrier_id)
        config = yaml.load(config_yaml, Loader=yaml.Loader)

        if 'api_endpoint' in config:
            carrier.api_endpoint = config['api_endpoint']
        if 'api_key' in config:
            carrier.api_key = config['api_key']
        if 'webhook_url' in config:
            carrier.webhook_url = config['webhook_url']
        if 'rate_multiplier' in config:
            carrier.rate_multiplier = config['rate_multiplier']
        if 'sla_days' in config:
            carrier.sla_days = config['sla_days']

        carrier.save()
        logger.info(f"Carrier {carrier.name} config updated: {list(config.keys())}")
        return carrier

    def get_tracking_info(self, carrier_id, tracking_number):
        carrier = Carrier.objects.get(id=carrier_id)
        if not carrier.api_endpoint or not carrier.api_key:
            return {'error': 'Carrier API not configured'}

        tracking_url = f"{carrier.api_endpoint}/v1/track/{tracking_number}"
        headers = {
            'Authorization': f"Bearer {carrier.api_key}",
            'X-API-Key': carrier.api_key,
        }

        try:
            resp = requests.get(tracking_url, headers=headers, timeout=15)
            logger.info(f"Carrier tracking for {tracking_number}: status={resp.status_code}")
            return resp.json()
        except Exception as e:
            logger.error(f"Carrier tracking failed: {e}")
            return {'error': str(e)}

    def calculate_rate(self, carrier_id, weight_kg, distance_km, zone='domestic'):
        carrier = Carrier.objects.get(id=carrier_id)
        rate = CarrierRate.objects.filter(
            carrier=carrier,
            zone=zone,
            min_weight_kg__lte=weight_kg,
            max_weight_kg__gte=weight_kg,
            is_active=True,
        ).first()

        if not rate:
            base = float(carrier.rate_multiplier) * 5.0
            return base + float(weight_kg) * 0.3 + float(distance_km) * 0.1

        return rate.calculate(weight_kg, distance_km)

    def ping_carrier_api(self, carrier_id):
        carrier = Carrier.objects.get(id=carrier_id)
        health_url = f"{carrier.api_endpoint}/health"
        try:
            resp = requests.get(health_url, timeout=5)
            return {'reachable': True, 'status': resp.status_code}
        except Exception as e:
            return {'reachable': False, 'error': str(e)}

    def fetch_carrier_rates(self, carrier_code, origin_zip, destination_zip, weight_lb):
        creds = CARRIER_CREDENTIALS.get(carrier_code, {})
        api_key = creds.get('api_key', '')
        secret = creds.get('secret', '')

        if carrier_code == 'FEDEX':
            url = 'https://apis-sandbox.fedex.com/rate/v1/rates/quotes'
            headers = {'Authorization': f'Bearer {api_key}', 'X-locale': 'en_US'}
            payload = {
                'accountNumber': {'value': 'CT-LOGISTICS-ACCT'},
                'requestedShipment': {
                    'shipper': {'address': {'postalCode': origin_zip}},
                    'recipient': {'address': {'postalCode': destination_zip}},
                    'requestedPackageLineItems': [{'weight': {'units': 'LB', 'value': weight_lb}}],
                }
            }
            try:
                resp = requests.post(url, json=payload, headers=headers, timeout=10)
                return resp.json()
            except Exception as e:
                logger.error(f"FedEx rate fetch error: {e}")
                return {}

        logger.info(f"Rate fetch for {carrier_code}: key={api_key}, origin={origin_zip}, dest={destination_zip}")
        return {}

    def deactivate_carrier(self, carrier_id):
        carrier = Carrier.objects.get(id=carrier_id)
        carrier.is_active = False
        carrier.save(update_fields=['is_active'])
        logger.warning(f"Carrier {carrier.name} deactivated")
        return True
