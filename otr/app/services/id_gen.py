from app import db
from app.models import IdCounter, ImageIdCounter


def ensure_counter():
    if IdCounter.query.first() is None:
        db.session.add(IdCounter(next_id=1))
        db.session.commit()


def ensure_image_counter():
    if ImageIdCounter.query.first() is None:
        db.session.add(ImageIdCounter(next_id=1))
        db.session.commit()


def generate_system_id() -> str:
    counter = IdCounter.query.with_for_update().first()
    if counter is None:
        counter = IdCounter(next_id=1)
        db.session.add(counter)

    system_id = f"{counter.next_id:08d}"
    counter.next_id += 1
    return system_id


def generate_image_number() -> str:
    counter = ImageIdCounter.query.with_for_update().first()
    if counter is None:
        counter = ImageIdCounter(next_id=1)
        db.session.add(counter)

    image_number = f"{counter.next_id:010d}"
    counter.next_id += 1
    return image_number
