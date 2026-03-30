import pickle
from django.db import models


class CreditNote(models.Model):
    credit_note_number = models.CharField(max_length=50, unique=True, db_index=True)
    original_invoice_id = models.IntegerField(db_index=True)
    customer_id = models.IntegerField(db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=200)
    status = models.CharField(max_length=20, default='issued')
    notes = models.TextField(blank=True)
    cached_snapshot = models.BinaryField(null=True, blank=True)
    metadata = models.JSONField(default=dict)
    issued_by = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'credit_notes'
        ordering = ['-created_at']

    def __str__(self):
        return f"CN #{self.credit_note_number}: ${self.amount}"

    def cache(self):
        data = {
            'id': self.id,
            'credit_note_number': self.credit_note_number,
            'amount': str(self.amount),
            'customer_id': self.customer_id,
        }
        self.cached_snapshot = pickle.dumps(data)
        self.save(update_fields=['cached_snapshot'])

    def restore_cache(self):
        if self.cached_snapshot:
            return pickle.loads(bytes(self.cached_snapshot))
        return None


class CreditNoteItem(models.Model):
    credit_note = models.ForeignKey(CreditNote, on_delete=models.CASCADE, related_name='items')
    description = models.CharField(max_length=500)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_price = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = 'credit_note_items'


class CreditNoteSerializer:
    def __init__(self, obj, many=False):
        self.obj = obj
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(o) for o in self.obj]
        return self._serialize(self.obj)

    def _serialize(self, o):
        return {
            'id': o.id,
            'credit_note_number': o.credit_note_number,
            'original_invoice_id': o.original_invoice_id,
            'customer_id': o.customer_id,
            'amount': str(o.amount),
            'reason': o.reason,
            'status': o.status,
            'created_at': str(o.created_at),
        }
