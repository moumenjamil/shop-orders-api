"""The shop's live order events (lab): every hour a few new orders, as the shop emits them.

Each order is created, then mostly paid, some cancelled, a few paid then refunded later; like real Kafka,
a few events are delivered twice. Keys are the order ids. Sent to the production topic order-events as
the shop's own login (shop_producer), so the data team's stream job and Assertix' watch test see live
traffic. Prints only counts.

Environment: KAFKA_BOOTSTRAP, KAFKA_PASSWORD (shop_producer), KAFKA_CA (path to the CA file),
TOPIC (default order-events), ORDERS (default 5).
"""
import json
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

from confluent_kafka import Producer


def events(n, now):
    out = []
    for _ in range(n):
        oid = f"ORD-{now:%Y%m%d}-{uuid.uuid4().hex[:6]}"
        t = now - timedelta(minutes=random.randint(5, 50))

        def ev(typ, at, **extra):
            return {"event_id": uuid.uuid4().hex, "type": typ, "order_id": oid,
                    "occurred_at": at.isoformat(timespec="milliseconds").replace("+00:00", "Z"), **extra}

        out.append(ev("created", t, customer_id=random.randint(1, 40), amount=round(random.uniform(9, 240), 2)))
        r = random.random()
        if r < 0.75:
            out.append(ev("paid", t + timedelta(seconds=random.randint(20, 300))))
            if random.random() < 0.15:
                out.append(ev("refunded", t + timedelta(minutes=random.randint(10, 40))))
        elif r < 0.9:
            out.append(ev("cancelled", t + timedelta(minutes=random.randint(1, 20))))
    out.sort(key=lambda e: e["occurred_at"])
    out += [e for e in list(out) if random.random() < 0.05]   # at-least-once delivery: the same event again
    return out


def main():
    topic = os.environ.get("TOPIC", "order-events")
    batch = events(int(os.environ.get("ORDERS", "5")), datetime.now(timezone.utc))
    producer = Producer({
        "bootstrap.servers": os.environ["KAFKA_BOOTSTRAP"], "security.protocol": "SASL_SSL",
        "sasl.mechanisms": "PLAIN", "sasl.username": "shop_producer",
        "sasl.password": os.environ["KAFKA_PASSWORD"], "ssl.ca.location": os.environ["KAFKA_CA"],
    })
    for e in batch:
        producer.produce(topic, key=e["order_id"], value=json.dumps(e))
    left = producer.flush(30)
    if left:
        raise SystemExit(f"{left} event(s) not delivered")
    kinds = {}
    for e in batch:
        kinds[e["type"]] = kinds.get(e["type"], 0) + 1
    print(f"sent {len(batch)} events for {len({e['order_id'] for e in batch})} orders to {topic}: "
          + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items()))
          + f"; {len(batch) - len({e['event_id'] for e in batch})} delivered twice")


if __name__ == "__main__":
    main()
