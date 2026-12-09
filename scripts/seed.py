"""Optional, repeatable demo data: python -m scripts.seed.

Creates the demo accounts, a small catalog and a booking history (returned loans
with reviews, an active loan that is overdue, pending requests, a chat and
notifications), so the dashboard, calendar and profiles have something to show.
Running it again changes nothing.
"""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Booking, Favorite, Item, Message, Notification, Review, User
from app.security import hash_password

DEMO_USERS = [
    ("Campus Admin", "admin@uni.edu.kz", "240103000", "AdminPass123!", "admin"),
    ("Alikhan Bokeikhan", "alikhan@uni.edu.kz", "240103001", "StudentPass123!", "user"),
    ("Dana Nurgali", "dana@uni.edu.kz", "240103002", "StudentPass123!", "user"),
    ("Timur Kassymov", "timur@uni.edu.kz", "240103003", "StudentPass123!", "user"),
]

# (owner email, title, description, category, condition, deposit)
DEMO_ITEMS = [
    ("alikhan@uni.edu.kz", "Introduction to Algorithms (CLRS, 4th Ed.)",
     "Hardcover textbook in great condition, no markings.", "textbooks", "like_new", 5000),
    ("alikhan@uni.edu.kz", "Casio FX-991EX ClassWiz calculator",
     "Allowed in most exams. Comes with a hard cover and fresh battery.", "calculators", "good", 2000),
    ("alikhan@uni.edu.kz", "Yamaha C40 classical guitar",
     "Full-size nylon-string guitar with a soft case and spare strings.", "musical_instruments", "good", 15000),
    ("dana@uni.edu.kz", "Calculus: Early Transcendentals (Stewart, 8th Ed.)",
     "A few pencil notes in chapters 3 and 4, otherwise clean.", "textbooks", "good", 0),
    ("dana@uni.edu.kz", "Arduino Uno starter kit",
     "Board, breadboard, sensors, LEDs and jumper wires in a box. Great for the embedded lab.", "electronics", "like_new", 8000),
    ("dana@uni.edu.kz", "Badminton set (2 rackets + shuttles)",
     "Two Yonex rackets and a tube of six feather shuttles.", "sports", "fair", 0),
    ("timur@uni.edu.kz", "TI-84 Plus CE graphing calculator",
     "Colour screen, USB cable included. Charged and reset.", "calculators", "like_new", 6000),
    ("timur@uni.edu.kz", "Logitech wireless presenter",
     "Laser pointer + slide clicker for your defence presentation.", "electronics", "new", 3000),
    ("timur@uni.edu.kz", "Football (size 5)",
     "Adidas match ball, pumped and ready for the campus pitch.", "sports", "good", 0),
    ("timur@uni.edu.kz", "Physics for Scientists and Engineers (Serway)",
     "Volume 1, mechanics and thermodynamics. Some highlighting.", "textbooks", "fair", 2000),
]


def _item(items, title_start):
    return next(i for t, i in items.items() if t.startswith(title_start))


def _seed_history(session, users, items):
    """Booking history relative to today, created only once."""
    today = date.today()
    alikhan, dana, timur = users["alikhan@uni.edu.kz"], users["dana@uni.edu.kz"], users["timur@uni.edu.kz"]

    def booking(item, borrower, start, end, status, purpose):
        requested = datetime.combine(today + timedelta(days=min(start, 0) - 2), time(12), tzinfo=timezone.utc)
        b = Booking(item_id=item.id, borrower_id=borrower.id, start_date=today + timedelta(days=start),
                    end_date=today + timedelta(days=end), status=status, purpose=purpose,
                    created_at=requested.replace(tzinfo=None) if session.bind.dialect.name == "sqlite" else requested)
        session.add(b)
        session.flush()
        return b

    def review(b, rating, comment, condition="good"):
        session.add(Review(booking_id=b.id, rating=rating, comment=comment, condition_on_return=condition))

    clrs = _item(items, "Introduction to Algorithms")
    casio = _item(items, "Casio")
    guitar = _item(items, "Yamaha")
    stewart = _item(items, "Calculus")
    arduino = _item(items, "Arduino")
    ti84 = _item(items, "TI-84")
    presenter = _item(items, "Logitech")

    # Finished loans with reviews -> lender ratings, top lenders, weekly chart.
    review(booking(clrs, dana, -40, -30, "returned", "Algorithms midterm preparation"), 5,
           "Perfect condition, Alikhan was super responsive.", "like_new")
    review(booking(casio, timur, -25, -20, "returned", "Linear algebra final exam"), 4,
           "Worked great, battery was a bit low.")
    review(booking(stewart, alikhan, -18, -10, "returned", "Calculus II retake"), 5,
           "Clean copy, notes were actually helpful!")
    review(booking(ti84, dana, -14, -7, "returned", "Statistics lab"), 5, "Like new. Thanks Timur!", "like_new")
    review(booking(arduino, timur, -12, -5, "returned", "Embedded systems project"), 3,
           "One sensor was missing, otherwise fine.", "fair")
    booking(guitar, timur, -9, -8, "rejected", "Weekend jam session")
    booking(presenter, alikhan, -6, -5, "cancelled", "Thesis pre-defence")

    # Active loan that is already overdue: shows the red OVERDUE badge and dashboard counter.
    overdue = booking(arduino, alikhan, -8, -1, "approved", "Robotics club demo")
    arduino.is_available = False
    # Active loan due soon.
    booking(casio, dana, -2, 3, "approved", "Physics quiz on Friday")
    casio.is_available = False
    # Pending requests waiting for the owners.
    pending = booking(guitar, dana, 2, 6, "pending", "Music club concert rehearsal")
    booking(ti84, alikhan, 5, 9, "pending", "Probability theory exam")

    now = datetime.now(timezone.utc)
    stamp = lambda minutes: (now - timedelta(minutes=minutes)).replace(  # noqa: E731
        tzinfo=None if session.bind.dialect.name == "sqlite" else timezone.utc)

    for minutes, (b, sender, body) in zip([190, 175, 170, 45], [
        (pending, dana, "Hi Alikhan! Could I pick the guitar up on Thursday after 4 pm?"),
        (pending, alikhan, "Sure, I'll be in the library lobby. Bring the deposit in cash please."),
        (pending, dana, "Deal, see you there 👍"),
        (overdue, dana, "Hey, the kit was due yesterday. When can you bring it back?"),
    ]):
        session.add(Message(booking_id=b.id, sender_id=sender.id, body=body, created_at=stamp(minutes)))

    for minutes, (user, kind, message, link) in zip([200, 170, 1500, 300, 2900, 45], [
        (alikhan, "booking_requested", "Dana Nurgali wants to borrow “Yamaha C40 classical guitar”", "/bookings"),
        (alikhan, "new_message", "Dana Nurgali wrote about “Yamaha C40 classical guitar”: Deal, see you there 👍", f"/bookings/{pending.id}/chat"),
        (alikhan, "review_received", "Dana Nurgali rated “Introduction to Algorithms (CLRS, 4th Ed.)” 5/5", f"/items/{clrs.id}"),
        (timur, "booking_requested", "Alikhan Bokeikhan wants to borrow “TI-84 Plus CE graphing calculator”", "/bookings"),
        (dana, "booking_approved", "Your request for “Casio FX-991EX ClassWiz calculator” was approved", "/bookings"),
        (alikhan, "new_message", "Dana Nurgali wrote about “Arduino Uno starter kit”: Hey, the kit was due yesterday.", f"/bookings/{overdue.id}/chat"),
    ]):
        session.add(Notification(user_id=user.id, kind=kind, message=message, link=link, created_at=stamp(minutes)))

    for user, item in [(dana, guitar), (dana, ti84), (alikhan, ti84), (timur, clrs), (alikhan, presenter)]:
        session.add(Favorite(user_id=user.id, item_id=item.id))


def main():
    with SessionLocal.begin() as session:
        users = {}
        for name, email, student_id, password, role in DEMO_USERS:
            user = session.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(name=name, email=email, student_id=student_id,
                            password_hash=hash_password(password), role=role, is_active=True)
                session.add(user)
                session.flush()
            elif user.password_hash == "!":
                user.password_hash = hash_password(password)
                user.role = role
            users[email] = user

        items = {}
        created_any = False
        for owner_email, title, description, category, condition, deposit in DEMO_ITEMS:
            owner = users[owner_email]
            item = session.scalar(select(Item).where(Item.owner_id == owner.id, Item.title == title))
            if item is None:
                item = Item(title=title, description=description, category=category, condition=condition,
                            owner_id=owner.id, deposit_kzt=deposit)
                session.add(item)
                session.flush()
                created_any = True
            items[title] = item

        demo_ids = [i.id for i in items.values()]
        has_history = session.scalar(select(Booking.id).where(Booking.item_id.in_(demo_ids)).limit(1))
        if created_any and not has_history:
            _seed_history(session, users, items)

    print(
        "Demo data is ready.\n"
        "  Admin:   admin@uni.edu.kz / AdminPass123!\n"
        "  Student: alikhan@uni.edu.kz / StudentPass123!\n"
        "  Student: dana@uni.edu.kz / StudentPass123!\n"
        "  Student: timur@uni.edu.kz / StudentPass123!"
    )


if __name__ == "__main__":
    main()
