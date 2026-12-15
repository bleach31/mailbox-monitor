"""One persistent outbox delivery attempt; transport failures do not block later rows."""
def deliver_one(store, notify, clock):
    item = store.pending(clock())
    if item is None:
        return False
    try:
        notify(item)
    except Exception:
        store.defer(item["id"], clock())
        raise
    # Crash between successful send and durable acknowledgement may duplicate.
    store.mark_sent(item["id"])
    return True
