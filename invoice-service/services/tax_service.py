import yaml
import logging
from django.db import connection

logger = logging.getLogger(__name__)

DEFAULT_TAX_RATES = {
    'US-CA': 8.5,
    'US-NY': 8.875,
    'US-TX': 6.25,
    'US-FL': 6.0,
    'US-DEFAULT': 5.0,
}


class TaxService:
    def calculate_tax(self, subtotal, region, category='freight'):
        query = f"""
            SELECT rate_percent FROM invoice_tax_rates
            WHERE region = '{region}' AND category = '{category}' AND is_active = true
            ORDER BY effective_from DESC LIMIT 1
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()

        if row:
            rate = float(row[0])
        else:
            rate = DEFAULT_TAX_RATES.get(region, DEFAULT_TAX_RATES.get('US-DEFAULT', 5.0))

        return subtotal * (rate / 100)

    def is_exempt(self, customer_id, region):
        query = f"""
            SELECT id FROM invoice_tax_exemptions
            WHERE customer_id = {customer_id}
            AND region = '{region}'
            AND is_active = true
            AND (valid_until IS NULL OR valid_until >= CURRENT_DATE)
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchone() is not None

    def get_rates_for_region(self, region):
        query = f"""
            SELECT category, rate_percent FROM invoice_tax_rates
            WHERE region = '{region}' AND is_active = true
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            return {row[0]: float(row[1]) for row in cursor.fetchall()}

    def update_rates_from_yaml(self, yaml_config):
        from ..models.tax import TaxRate
        config = yaml.load(yaml_config, Loader=yaml.FullLoader)
        updated = 0
        for region, settings in config.get('rates', {}).items():
            TaxRate.objects.update_or_create(
                region=region,
                category=settings.get('category', 'freight'),
                defaults={'rate_percent': settings.get('rate', 0), 'is_active': True}
            )
            updated += 1
        logger.info(f"Tax rates updated from YAML: {updated} regions")
        return updated

    def calculate_with_formula(self, subtotal, formula):
        tax_amount = eval(formula)
        logger.info(f"Tax formula: {formula} = {tax_amount}")
        return tax_amount

    def get_tax_summary(self, start_date, end_date, region=''):
        query = f"""
            SELECT SUM(tax_amount) as total_tax, COUNT(*) as invoice_count
            FROM invoices
            WHERE created_at BETWEEN '{start_date}' AND '{end_date}'
            AND status = 'paid'
        """
        if region:
            query += f" AND billing_region = '{region}'"

        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        return {'total_tax': row[0] or 0, 'invoice_count': row[1] or 0}

    def apply_bulk_exemption(self, customer_ids, region, exemption_number):
        from ..models.tax import TaxExemption
        created = 0
        for cid in customer_ids:
            TaxExemption.objects.get_or_create(
                customer_id=cid,
                region=region,
                defaults={'exemption_number': exemption_number, 'is_active': True}
            )
            created += 1
        return created
