"""Fill the database with demo data:  python manage.py seed_demo [--reset]

Bookings are pushed through the real service functions, so transactions,
commission and deposit refunds in the demo data are produced by the same
code the website uses.
"""
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from bookings import services
from bookings.models import BorrowRequest
from communities.models import Community, Membership
from feedback.models import Complaint, Review
from items.models import Category, Item

User = get_user_model()
PASSWORD = "demo1234"

CATEGORIES = [
    ("Tools", "bi-tools"),
    ("Kitchen", "bi-cup-hot"),
    ("Electronics & Cameras", "bi-camera"),
    ("Books", "bi-book"),
    ("Sports & Outdoors", "bi-bicycle"),
    ("Party & Events", "bi-balloon"),
    ("Garden", "bi-flower1"),
    ("Travel", "bi-luggage"),
    ("Music", "bi-music-note-beamed"),
    ("Games & Toys", "bi-controller"),
    ("Other", "bi-box-seam"),
]

USERS = [
    # username, first, last, email, phone, address, bio
    ("anita", "Anita", "Menon", "anita@example.com", "9847000001", "Lakeview Residency, Kochi", "Block secretary. Happy to help neighbours share things."),
    ("rahul", "Rahul", "Nair", "rahul@example.com", "9847000002", "Lakeview Residency, Flat 4B", "DIY enthusiast with way too many tools."),
    ("meera", "Meera", "Pillai", "meera@example.com", "9847000003", "Lakeview Residency, Flat 2A", "Book lover and weekend baker."),
    ("joseph", "Joseph", "Mathew", "joseph@example.com", "9847000004", "St. Thomas College Road", "Photographer and trekker. Gear is meant to be used."),
    ("priya", "Priya", "Raj", "priya@example.com", "9847000005", "Kakkanad", "Moving homes soon, borrowing a lot!"),
    ("arun", "Arun", "Kumar", "arun@example.com", "9847000006", "Kakkanad", "Cyclist and amateur guitarist."),
]

COMMUNITIES = [
    ("Lakeview Residency", "Kochi, Kerala", "A friendly apartment community of 120 families on the lake. Share tools, kitchen gear and books with your neighbours.", "anita"),
    ("St. Thomas College Campus", "Thrissur, Kerala", "Students and staff sharing cameras, sports gear, books and project equipment.", "joseph"),
    ("Kakkanad Neighbourhood Circle", "Kakkanad, Kochi", "Residents of Kakkanad lending party supplies, garden tools and travel gear.", "arun"),
]

# title, owner, category, condition, description, fee/day, deposit, communities(idx), colour
ITEMS = [
    ("Bosch Cordless Drill Kit", "rahul", "Tools", "good", "18V cordless drill with 2 batteries, charger and a 40-piece bit set. Great for furniture assembly and wall mounting.", 40, 500, [0, 2], "#c0623a"),
    ("Extension Ladder (8 ft)", "rahul", "Tools", "good", "Sturdy aluminium ladder. Needs two hands to carry down the stairs.", 0, 200, [0], "#7a8b99"),
    ("Pressure Cooker 7L", "meera", "Kitchen", "good", "Large stainless steel pressure cooker, ideal for functions and big batches.", 0, 0, [0, 2], "#b9812e"),
    ("Stand Mixer", "meera", "Kitchen", "new", "Kitchen stand mixer with dough hook and whisk. Used only a handful of times.", 60, 1000, [0], "#a8456b"),
    ("Cookbook Collection (Kerala & South Indian)", "meera", "Books", "good", "Five well-loved regional cookbooks. Handle with care - a few handwritten notes inside!", 0, 0, [0, 1, 2], "#6b5b95"),
    ("DSLR Camera (Canon 1500D) + Lens", "joseph", "Electronics & Cameras", "good", "Canon DSLR with 18-55mm lens, 2 batteries, 32GB card and a padded bag.", 150, 3000, [1], "#2c5d63"),
    ("4-Person Camping Tent", "joseph", "Sports & Outdoors", "good", "Waterproof dome tent, easy to pitch in 10 minutes. Ground sheet included.", 80, 800, [1, 2], "#4f7d3a"),
    ("Trekking Backpack 60L", "joseph", "Travel", "fair", "60-litre rucksack with rain cover. Well used but comfortable.", 30, 300, [1], "#8a5a44"),
    ("Acoustic Guitar", "arun", "Music", "good", "Yamaha F310 acoustic guitar with a soft case and spare strings.", 50, 1500, [2], "#a0522d"),
    ("Mountain Bike (21 speed)", "arun", "Sports & Outdoors", "good", "Medium-frame mountain bike, recently serviced. Helmet included.", 100, 1000, [2], "#2e6f95"),
    ("Projector (HD) with Screen", "anita", "Electronics & Cameras", "good", "Portable HD projector with a 100-inch foldable screen. Great for movie nights and presentations.", 120, 2000, [0, 2], "#444e86"),
    ("Party Tables & Chairs Set", "anita", "Party & Events", "fair", "2 folding tables and 10 chairs. Perfect for birthdays.", 0, 500, [0], "#c06c84"),
    ("Garden Tool Set", "priya", "Garden", "good", "Spade, rake, pruning shears and a watering can.", 0, 0, [2], "#5e8c31"),
    ("Board Games Bundle", "priya", "Games & Toys", "good", "Catan, Ludo, Monopoly and Uno. All pieces counted!", 20, 0, [0, 2], "#d1495b"),
]


def make_image(title, colour):
    """Simple generated tile so the demo looks good without stock photos."""
    from PIL import Image, ImageDraw, ImageFont

    w, h = 800, 600
    img = Image.new("RGB", (w, h), colour)
    draw = ImageDraw.Draw(img)
    # soft diagonal highlight
    for i in range(0, h, 4):
        shade = int(40 * (1 - i / h))
        draw.line([(0, i), (w, i)], fill=tuple(min(255, c + shade) for c in img.getpixel((0, i))))
    draw.ellipse([w - 330, -120, w + 120, 330], fill=tuple(min(255, int(c * 0.82 + 40)) for c in img.getpixel((w - 1, 0))))
    try:
        font = ImageFont.load_default(size=54)
    except TypeError:  # very old Pillow
        font = ImageFont.load_default()
    words, lines, line = title.split(), [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=font) > w - 120 and line:
            lines.append(line)
            line = word
        else:
            line = trial
    lines.append(line)
    y = h - 70 - 62 * len(lines)
    for ln in lines:
        draw.text((60, y), ln, fill="white", font=font)
        y += 62
    buf = BytesIO()
    img.save(buf, "JPEG", quality=85)
    return ContentFile(buf.getvalue())


class Command(BaseCommand):
    help = "Create demo users, communities, items, bookings, reviews and complaints."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete all existing data first.")

    def handle(self, *args, **opts):
        if opts["reset"]:
            call_command("flush", interactive=False, verbosity=0)
            self.stdout.write("Existing data removed.")
        elif User.objects.filter(username="admin").exists():
            self.stdout.write(self.style.WARNING("Demo data already exists. Use --reset to rebuild it."))
            return

        today = timezone.localdate()
        d = lambda n: today + timedelta(days=n)  # noqa: E731

        # ---- users ---------------------------------------------------------
        admin = User.objects.create_superuser("admin", "admin@sharenest.local", PASSWORD, first_name="Site", last_name="Admin")
        users = {}
        for username, first, last, email, phone, address, bio in USERS:
            u = User.objects.create_user(username, email, PASSWORD, first_name=first, last_name=last)
            u.profile.phone, u.profile.address, u.profile.bio = phone, address, bio
            u.profile.save()
            users[username] = u

        # ---- categories ----------------------------------------------------
        cats = {name: Category.objects.create(name=name, icon=icon) for name, icon in CATEGORIES}

        # ---- communities & memberships --------------------------------------
        comms = []
        for name, location, desc, manager in COMMUNITIES:
            c = Community.objects.create(name=name, location=location, description=desc, manager=users[manager])
            Membership.objects.create(user=users[manager], community=c, status="approved", decided_at=timezone.now())
            comms.append(c)
        # keys are positions in the COMMUNITIES list (managers are already members)
        approved = {
            0: ["rahul", "meera", "priya", "arun"],
            1: ["anita", "rahul", "meera", "priya"],
            2: ["anita", "rahul", "meera", "joseph", "priya"],
        }
        for idx, names in approved.items():
            for n in names:
                Membership.objects.get_or_create(
                    user=users[n], community=comms[idx], defaults={"status": "approved", "decided_at": timezone.now()}
                )
        # pending join requests for the manager to act on
        Membership.objects.create(user=users["arun"], community=comms[1], status="pending")
        Membership.objects.create(user=users["joseph"], community=comms[0], status="pending")

        # ---- items -----------------------------------------------------------
        items = {}
        for title, owner, cat, cond, desc, fee, dep, c_idx, colour in ITEMS:
            it = Item(
                owner=users[owner], title=title, category=cats[cat], condition=cond, description=desc,
                borrow_fee=Decimal(fee), security_deposit=Decimal(dep),
            )
            try:
                it.image.save(f"{title[:20].replace(' ', '_').replace('(', '').replace(')', '')}.jpg", make_image(title, colour), save=False)
            except Exception as exc:  # pragma: no cover - Pillow problems should not stop seeding
                self.stdout.write(self.style.WARNING(f"No image for {title}: {exc}"))
            it.save()
            it.communities.set([comms[i] for i in c_idx])
            items[title.split(" (")[0].split(" +")[0]] = it
        item = lambda key: next(v for k, v in items.items() if k.startswith(key))  # noqa: E731

        # ---- bookings (pushed through the real life-cycle code) ---------------
        def booking(it, borrower, start, end, msg="", status="pending", note="", condition="good", ret_note=""):
            req = BorrowRequest(item=it, borrower=users[borrower], start_date=start, end_date=end, message=msg)
            req.compute_money()
            req.save()
            steps = ["pending", "approved", "paid", "borrowed", "return_pending", "completed"]
            if status == "rejected":
                services.reject(req, note or "Sorry, not available then.")
                return req
            if status == "cancelled":
                services.cancel(req)
                return req
            target = steps.index(status)
            if target >= 1:
                services.approve(req, note)
            if target >= 2 and req.needs_payment:
                services.pay(req)
            if target >= 3:
                services.hand_over(req)
            if target >= 4:
                services.mark_returned(req)
            if target >= 5:
                services.confirm_return(req, condition, ret_note)
            req.refresh_from_db()
            return req

        # completed - free
        b1 = booking(item("Pressure Cooker"), "priya", d(-30), d(-28), "Need it for a housewarming.", "completed")
        # completed - paid, deposit refunded, commission 10%
        b2 = booking(item("Bosch"), "meera", d(-20), d(-17), "Hanging shelves this weekend.", "completed")
        b3 = booking(item("DSLR"), "rahul", d(-15), d(-12), "Cousin's engagement photos.", "completed")
        # completed - damaged, deposit forfeited
        b4 = booking(item("4-Person"), "priya", d(-40), d(-38), "Weekend trip to Munnar.", "completed",
                     condition="damaged", ret_note="Two tent pegs lost and a small tear in the fly sheet.")
        # completed - free book loan
        b5 = booking(item("Cookbook"), "rahul", d(-25), d(-18), "", "completed")

        # currently borrowed, one overdue
        booking(item("Acoustic"), "joseph", d(-3), d(3), "Learning for a college fest.", "borrowed")
        booking(item("Projector"), "meera", d(-6), d(-1), "Movie night with the block.", "borrowed")
        # return waiting for the owner's check
        booking(item("Stand Mixer"), "priya", d(-4), d(-1), "Birthday cake baking.", "return_pending")
        # paid, waiting for handover
        booking(item("Mountain Bike"), "anita", d(1), d(3), "Morning rides.", "paid")
        # approved, waiting for payment
        booking(item("Trekking"), "rahul", d(5), d(8), "Western Ghats trek.", "approved", note="Pick up from my flat anytime after 6 pm.")
        # pending requests (owner action needed)
        booking(item("Bosch"), "priya", d(2), d(4), "Need to put up curtain rods.")
        booking(item("Party Tables"), "rahul", d(10), d(11), "Son's birthday party.")
        booking(item("DSLR"), "meera", d(7), d(9), "Photoshoot for my blog.")
        # rejected / cancelled
        booking(item("Garden"), "meera", d(3), d(4), "Repotting plants.", "rejected", note="Lent to someone else already.")
        booking(item("Board Games"), "rahul", d(6), d(7), "", "cancelled")

        # ---- reviews -------------------------------------------------------------
        def review(req, reviewer, reviewee, rating, comment):
            Review.objects.create(request=req, reviewer=users[reviewer], reviewee=users[reviewee], rating=rating, comment=comment)

        review(b1, "priya", "meera", 5, "Super friendly and the cooker was spotless. Thank you!")
        review(b1, "meera", "priya", 5, "Returned on time, great borrower.")
        review(b2, "meera", "rahul", 5, "Drill worked perfectly and Rahul even lent extra bits.")
        review(b2, "rahul", "meera", 4, "Returned clean and on time.")
        review(b3, "rahul", "joseph", 5, "Excellent camera, Joseph explained everything. Highly recommended.")
        review(b4, "priya", "joseph", 3, "Tent was fine but the deposit dispute was awkward.")
        review(b4, "joseph", "priya", 2, "Returned damaged and a day late.")
        review(b5, "rahul", "meera", 5, "Loved the recipes!")

        # ---- complaints -------------------------------------------------------------
        Complaint.objects.create(
            complainant=users["joseph"], against_user=users["priya"], request=b4, item=b4.item, community=comms[1],
            category="return", subject="Tent returned damaged",
            description="The tent came back with a tear in the fly sheet and two missing pegs. I kept the deposit but she disagrees. Please look into it.",
        )
        Complaint.objects.create(
            complainant=users["meera"], item=item("Extension Ladder"), against_user=users["rahul"], community=comms[0],
            category="item", subject="Ladder listing photo is misleading", status="in_review",
            description="The ladder listing says 8 ft but the photo looks like a smaller step ladder. Could someone verify?",
            admin_response="Contacted the owner to update the listing.",
        )
        Complaint.objects.create(
            complainant=users["priya"], category="other", subject="Suggestion: add pickup time slots",
            description="It would be handy if owners could state pickup time slots on the item page.", status="resolved",
            admin_response="Thanks! Please mention the slot in the note when you accept a request - noted for a future update.",
        )

        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write(f"  Admin login : admin / {PASSWORD}")
        self.stdout.write(f"  Managers    : anita (Lakeview Residency), joseph (St. Thomas), arun (Kakkanad) / {PASSWORD}")
        self.stdout.write(f"  Members     : rahul, meera, priya / {PASSWORD}")
