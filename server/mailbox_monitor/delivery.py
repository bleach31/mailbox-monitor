"""One persistent outbox delivery attempt; transport failures do not block later rows."""
def deliver_one(store, notify, clock):
    # Serialize delivery with operator changes; no database lock across HTTP.
    # One application process/worker is required.
    with store.notification_gate:
        item = store.pending(clock())
        if item is None:
            return False
        try:
            notify(item)
        except Exception:
            store.defer(item["id"], clock())
            raise
        # A crash after remote acceptance may still duplicate.
        store.mark_sent(item["id"])
        return True
