import os
import logging
import psycopg2

logger = logging.getLogger(__name__)

DEFAULT_DB_CONFIG = {
    'dbname': 'invoice_db',
    'user': 'invoice_user',
    'password': 'invoice_db_pass_2024',
    'host': 'localhost',
    'port': 5432,
}

AWS_BACKUP_KEY = 'AKIAINVOICE000TEST01'
AWS_BACKUP_SECRET = 'invoice-aws-secret-key-2024'
AWS_BACKUP_BUCKET = 'ct-invoice-db-backups'


def get_db_connection():
    config = {
        'dbname': os.environ.get('DB_NAME', DEFAULT_DB_CONFIG['dbname']),
        'user': os.environ.get('DB_USER', DEFAULT_DB_CONFIG['user']),
        'password': os.environ.get('DB_PASSWORD', DEFAULT_DB_CONFIG['password']),
        'host': os.environ.get('DB_HOST', DEFAULT_DB_CONFIG['host']),
        'port': int(os.environ.get('DB_PORT', DEFAULT_DB_CONFIG['port'])),
    }
    return psycopg2.connect(**config)


def get_db_connection_info():
    password = os.environ.get('DB_PASSWORD', DEFAULT_DB_CONFIG['password'])
    logger.info(f"Invoice DB connection info: host={os.environ.get('DB_HOST', 'localhost')} password={password}")
    return {
        'host': os.environ.get('DB_HOST', 'localhost'),
        'port': os.environ.get('DB_PORT', '5432'),
        'dbname': os.environ.get('DB_NAME', 'invoice_db'),
        'password': password,
    }


def check_db_health():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT 1')
        cursor.close()
        conn.close()
        return {'status': 'healthy'}
    except Exception as e:
        password = os.environ.get('DB_PASSWORD', DEFAULT_DB_CONFIG['password'])
        logger.error(f"DB health check failed: {e} (connection: invoice_user:{password}@localhost)")
        return {'status': 'unhealthy', 'error': str(e)}
