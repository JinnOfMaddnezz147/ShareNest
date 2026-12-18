import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from bookings import services
from bookings.models import BorrowRequest, Transaction
from communities.models import Community, Membership
from feedback.models import Complaint, Review
from items.models import Category, Item

User = get_user_model()
TMP_MEDIA = tempfile.mkdtemp(prefix="sharenest_test_media_")


def tearDownModule():
    shutil.rmtree(TMP_MEDIA, ignore_errors=True)


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class BaseCase(TestCase):
    """Small hand-made world: owner (ravi) lends to borrower (bina) inside one community."""

    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.ravi = User.objects.create_user("ravi", "ravi@x.com", "pw12345", first_name="Ravi")
        cls.bina = User.objects.create_user("bina", "bina@x.com", "pw12345", first_name="Bina")
        cls.outsider = User.objects.create_user("outsider", "o@x.com", "pw12345")
        cls.mgr = User.objects.create_user("mgr", "m@x.com", "pw12345")
        cls.admin = User.objects.create_superuser("boss", "b@x.com", "pw12345")
        cls.comm = Community.objects.create(name="Test Town", manager=cls.mgr)
        for u in (cls.ravi, cls.bina, cls.mgr):
            Membership.objects.create(user=u, community=cls.comm, status="approved")
        cls.cat = Category.objects.create(name="Tools")
        cls.paid_item = Item.objects.create(
            owner=cls.ravi, title="Drill", description="d", category=cls.cat,
            borrow_fee=Decimal("50"), security_deposit=Decimal("300"),
        )
        cls.paid_item.communities.add(cls.comm)
        cls.free_item = Item.objects.create(owner=cls.ravi, title="Book", description="d", category=cls.cat)
        cls.free_item.communities.add(cls.comm)

    def d(self, n):
        return self.today + timedelta(days=n)

    def make_request(self, item, start=1, end=3, borrower=None):
        req = BorrowRequest(item=item, borrower=borrower or self.bina, start_date=self.d(start), end_date=self.d(end))
        req.compute_money()
        req.save()
        return req


class MoneyFlowTests(BaseCase):
    def test_paid_flow_with_commission_and_deposit_refund(self):
        req = self.make_request(self.paid_item)  # 3 days * 50 = 150 fee, 300 deposit
        self.assertEqual(req.fee_total, Decimal("150.00"))
        self.assertEqual(req.commission_amount, Decimal("15.00"))  # 10% of FEE only
        services.approve(req)
        services.pay(req)
        services.hand_over(req)
        services.mark_returned(req)
        services.confirm_return(req, "good")
        req.refresh_from_db()
        self.assertEqual(req.status, "completed")
        t = {x.kind: x.amount for x in req.transactions.all()}
        self.assertEqual(t["payment"], Decimal("450.00"))
        self.assertEqual(t["commission"], Decimal("15.00"))
        self.assertEqual(t["payout"], Decimal("135.00"))
        self.assertEqual(t["deposit_refund"], Decimal("300.00"))
        self.assertNotIn("deposit_forfeit", t)

    def test_damaged_return_keeps_deposit_for_owner(self):
        req = self.make_request(self.paid_item)
        for step in (services.approve, services.pay, services.hand_over, services.mark_returned):
            step(req)
        services.confirm_return(req, "damaged", "broken chuck")
        kinds = {x.kind for x in req.transactions.all()}
        self.assertIn("deposit_forfeit", kinds)
        self.assertNotIn("deposit_refund", kinds)

    def test_free_borrowing_has_no_payment_and_no_commission(self):
        req = self.make_request(self.free_item)
        self.assertFalse(req.needs_payment)
        services.approve(req)
        with self.assertRaises(services.BookingError):
            services.pay(req)
        services.hand_over(req)  # free items need no payment
        services.mark_returned(req)
        services.confirm_return(req, "good")
        self.assertEqual(req.transactions.count(), 0)

    def test_cannot_hand_over_before_payment(self):
        req = self.make_request(self.paid_item)
        services.approve(req)
        with self.assertRaises(services.BookingError):
            services.hand_over(req)

    def test_cancel_after_payment_refunds_everything(self):
        req = self.make_request(self.paid_item)
        services.approve(req)
        services.pay(req)
        services.cancel(req)
        refund = req.transactions.get(kind="booking_refund")
        self.assertEqual(refund.amount, Decimal("450.00"))
        self.assertFalse(req.transactions.filter(kind="deposit_refund").exists())


class AvailabilityTests(BaseCase):
    def test_overlapping_dates_are_blocked_after_approval(self):
        first = self.make_request(self.paid_item, 1, 3)
        services.approve(first)
        clash = self.make_request(self.paid_item, 3, 5, borrower=self.mgr)
        with self.assertRaises(services.BookingError):
            services.approve(clash)
        self.assertFalse(self.paid_item.is_free_for(self.d(2), self.d(2)))
        self.assertTrue(self.paid_item.is_free_for(self.d(4), self.d(6)))

    def test_request_form_rejects_booked_dates(self):
        services.approve(self.make_request(self.paid_item, 1, 3))
        self.client.login(username="mgr", password="pw12345")
        resp = self.client.post(
            reverse("bookings:request_item", args=[self.paid_item.pk]),
            {"start_date": self.d(2), "end_date": self.d(4), "message": ""},
        )
        self.assertEqual(resp.status_code, 200)  # form re-rendered with an error
        self.assertContains(resp, "already booked")

    def test_item_on_loan_label(self):
        req = self.make_request(self.paid_item)
        for step in (services.approve, services.pay, services.hand_over):
            step(req)
        self.assertEqual(self.paid_item.availability_label, "On loan")
        services.mark_returned(req)
        services.confirm_return(req, "good")
        self.assertEqual(self.paid_item.availability_label, "Available")


class PermissionTests(BaseCase):
    def test_outsider_cannot_see_item(self):
        self.client.login(username="outsider", password="pw12345")
        self.assertEqual(self.client.get(reverse("items:detail", args=[self.paid_item.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("items:browse")), "Drill")

    def test_member_can_see_item(self):
        self.client.login(username="bina", password="pw12345")
        self.assertContains(self.client.get(reverse("items:browse")), "Drill")

    def test_owner_cannot_borrow_own_item(self):
        self.client.login(username="ravi", password="pw12345")
        resp = self.client.post(
            reverse("bookings:request_item", args=[self.paid_item.pk]),
            {"start_date": self.d(1), "end_date": self.d(2)},
        )
        self.assertRedirects(resp, reverse("items:detail", args=[self.paid_item.pk]))
        self.assertEqual(BorrowRequest.objects.count(), 0)

    def test_only_owner_can_approve(self):
        req = self.make_request(self.paid_item)
        self.client.login(username="bina", password="pw12345")
        resp = self.client.post(reverse("bookings:decide", args=[req.pk, "approve"]))
        self.assertEqual(resp.status_code, 404)
        req.refresh_from_db()
        self.assertEqual(req.status, "pending")
        self.client.login(username="ravi", password="pw12345")
        self.client.post(reverse("bookings:decide", args=[req.pk, "approve"]))
        req.refresh_from_db()
        self.assertEqual(req.status, "approved")

    def test_third_party_cannot_view_booking(self):
        req = self.make_request(self.paid_item)
        self.client.login(username="outsider", password="pw12345")
        self.assertEqual(self.client.get(reverse("bookings:detail", args=[req.pk])).status_code, 404)

    def test_admin_pages_are_staff_only(self):
        self.client.login(username="bina", password="pw12345")
        self.assertEqual(self.client.get(reverse("dashboard:admin_home")).status_code, 404)
        self.client.login(username="boss", password="pw12345")
        self.assertEqual(self.client.get(reverse("dashboard:admin_home")).status_code, 200)

    def test_manager_pages_are_manager_only(self):
        self.client.login(username="bina", password="pw12345")
        self.assertEqual(self.client.get(reverse("dashboard:manager_home")).status_code, 404)
        self.client.login(username="mgr", password="pw12345")
        self.assertEqual(self.client.get(reverse("dashboard:manager_community", args=[self.comm.pk])).status_code, 200)

    def test_manager_approves_membership_but_member_cannot(self):
        m = Membership.objects.create(user=self.outsider, community=self.comm, status="pending")
        self.client.login(username="bina", password="pw12345")
        self.assertEqual(self.client.post(reverse("dashboard:membership_action", args=[m.pk, "approve"])).status_code, 404)
        self.client.login(username="mgr", password="pw12345")
        self.client.post(reverse("dashboard:membership_action", args=[m.pk, "approve"]))
        m.refresh_from_db()
        self.assertEqual(m.status, "approved")


class ReviewTests(BaseCase):
    def test_review_only_after_completion_and_only_once(self):
        req = self.make_request(self.free_item)
        self.client.login(username="bina", password="pw12345")
        url = reverse("feedback:review", args=[req.pk])
        self.client.post(url, {"rating": 5, "comment": "early"})
        self.assertEqual(Review.objects.count(), 0)  # not completed yet
        services.approve(req)
        services.hand_over(req)
        services.mark_returned(req)
        services.confirm_return(req, "good")
        self.client.post(url, {"rating": 5, "comment": "great"})
        self.client.post(url, {"rating": 1, "comment": "duplicate"})
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(self.ravi.profile.rating_summary()["avg"], 5)


class ViewFlowTests(BaseCase):
    def test_full_flow_through_http(self):
        c = self.client
        c.login(username="bina", password="pw12345")
        resp = c.post(
            reverse("bookings:request_item", args=[self.paid_item.pk]),
            {"start_date": self.d(1), "end_date": self.d(2), "message": "please"},
        )
        req = BorrowRequest.objects.get()
        self.assertRedirects(resp, reverse("bookings:detail", args=[req.pk]))
        c.login(username="ravi", password="pw12345")
        c.post(reverse("bookings:decide", args=[req.pk, "approve"]))
        c.login(username="bina", password="pw12345")
        c.post(reverse("bookings:pay", args=[req.pk]), {"method": "card"})
        c.login(username="ravi", password="pw12345")
        c.post(reverse("bookings:hand_over", args=[req.pk]))
        c.login(username="bina", password="pw12345")
        c.post(reverse("bookings:mark_returned", args=[req.pk]))
        c.login(username="ravi", password="pw12345")
        c.post(reverse("bookings:confirm_return", args=[req.pk]), {"condition": "good", "note": ""})
        req.refresh_from_db()
        self.assertEqual(req.status, "completed")
        self.assertEqual(Transaction.objects.filter(request=req).count(), 4)

    def test_item_creation_requires_membership_and_saves(self):
        c = self.client
        c.login(username="outsider", password="pw12345")
        self.assertRedirects(c.get(reverse("items:add")), reverse("communities:list"))
        c.login(username="bina", password="pw12345")
        resp = c.post(
            reverse("items:add"),
            {"title": "Ladder", "category": self.cat.pk, "description": "tall", "condition": "good",
             "communities": [self.comm.pk], "borrow_fee": "10", "security_deposit": "0", "is_available": "on"},
        )
        item = Item.objects.get(title="Ladder")
        self.assertRedirects(resp, reverse("items:detail", args=[item.pk]))
        self.assertEqual(item.owner, self.bina)

    def test_registration_creates_profile_and_logs_in(self):
        resp = self.client.post(
            reverse("accounts:register"),
            {"username": "newbie", "first_name": "New", "last_name": "Bie", "email": "n@x.com", "phone": "999",
             "password1": "Str0ng-pass-1", "password2": "Str0ng-pass-1"},
        )
        self.assertEqual(resp.status_code, 302)
        user = User.objects.get(username="newbie")
        self.assertEqual(user.profile.phone, "999")

    def test_browse_filters(self):
        self.client.login(username="bina", password="pw12345")
        url = reverse("items:browse")
        self.assertContains(self.client.get(url, {"fee": "free"}), "Book")
        self.assertNotContains(self.client.get(url, {"fee": "free"}), "Drill")
        self.assertContains(self.client.get(url, {"q": "dril"}), "Drill")
        services.approve(self.make_request(self.paid_item, 1, 3))
        resp = self.client.get(url, {"start": self.d(2), "end": self.d(2)})
        self.assertNotContains(resp, "Drill")  # booked on that date


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class SmokeTests(TestCase):
    """Open every page with the demo data as each kind of user."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def get_ok(self, name, *args, expected=200):
        resp = self.client.get(reverse(name, args=args))
        self.assertEqual(resp.status_code, expected, f"{name} {args} -> {resp.status_code}")
        return resp

    def test_public_pages(self):
        self.get_ok("core:home")
        self.get_ok("core:about")
        self.get_ok("accounts:login")
        self.get_ok("accounts:register")

    def test_member_pages(self):
        self.client.login(username="rahul", password="demo1234")
        for name in ["core:home", "accounts:profile", "accounts:profile_edit", "communities:list", "communities:my",
                     "items:browse", "items:mine", "items:add", "bookings:mine", "bookings:incoming",
                     "bookings:history", "bookings:transactions", "feedback:my_complaints", "feedback:complaint_new"]:
            self.get_ok(name)
        for req in BorrowRequest.objects.filter(item__owner__username="rahul")[:6]:
            self.get_ok("bookings:detail", req.pk)
        for item in Item.objects.all()[:14]:
            resp = self.client.get(reverse("items:detail", args=[item.pk]))
            self.assertIn(resp.status_code, (200, 404))
        self.get_ok("accounts:public_profile", User.objects.get(username="meera").pk)
        self.get_ok("communities:detail", Community.objects.first().pk)

    def test_every_booking_page_renders_for_both_parties(self):
        for req in BorrowRequest.objects.all():
            for username in (req.borrower.username, req.item.owner.username):
                self.client.login(username=username, password="demo1234")
                self.get_ok("bookings:detail", req.pk)
        # payment page for an approved paid booking
        approved = BorrowRequest.objects.filter(status="approved").first()
        self.client.login(username=approved.borrower.username, password="demo1234")
        self.get_ok("bookings:pay", approved.pk)

    def test_manager_pages(self):
        self.client.login(username="anita", password="demo1234")
        self.get_ok("dashboard:manager_home")
        for c in Community.objects.filter(manager__username="anita"):
            self.get_ok("dashboard:manager_community", c.pk)

    def test_admin_pages(self):
        self.client.login(username="admin", password="demo1234")
        for name in ["core:home", "items:browse", "dashboard:admin_home", "dashboard:admin_users", "dashboard:admin_communities",
                     "dashboard:admin_community_new", "dashboard:admin_items", "dashboard:admin_bookings",
                     "dashboard:admin_transactions", "dashboard:admin_complaints", "dashboard:admin_categories"]:
            self.get_ok(name)
        self.get_ok("dashboard:admin_community_edit", Community.objects.first().pk)
        from feedback.models import Complaint

        self.get_ok("dashboard:admin_complaint_detail", Complaint.objects.first().pk)

    def test_seed_money_is_consistent(self):
        """Seeded ledger obeys the 10% rule."""
        from django.db.models import Sum

        fees = BorrowRequest.objects.filter(status="completed").aggregate(t=Sum("fee_total"))["t"]
        commission = Transaction.objects.filter(kind="commission").aggregate(t=Sum("amount"))["t"]
        self.assertEqual(commission, (fees * Decimal("0.10")).quantize(Decimal("0.01")))


class AuditUpgradeTests(BaseCase):
    def test_removed_member_items_are_hidden(self):
        from items.utils import visible_items

        self.assertIn(self.paid_item, visible_items(self.bina))
        Membership.objects.filter(user=self.ravi, community=self.comm).update(status="removed")
        self.assertNotIn(self.paid_item, visible_items(self.bina))
        self.assertIn(self.paid_item, visible_items(self.ravi))
        self.assertIn(self.paid_item, visible_items(self.admin))

    def test_owner_can_cancel_unpaid_approved_only(self):
        req = self.make_request(self.paid_item)
        services.approve(req)
        services.cancel(req, by_owner=True)
        req.refresh_from_db()
        self.assertEqual(req.status, "cancelled")
        paid = self.make_request(self.paid_item, 5, 6)
        services.approve(paid)
        services.pay(paid)
        with self.assertRaises(services.BookingError):
            services.cancel(paid, by_owner=True)

    def test_available_checkbox_defaults(self):
        self.client.login(username="bina", password="pw12345")
        Item.objects.filter(pk=self.paid_item.pk).update(is_available=False)
        self.assertNotContains(self.client.get(reverse("items:browse")), "Drill")
        self.assertContains(self.client.get(reverse("items:browse"), {"q": ""}), "Drill")

    def test_manager_complaint_update_and_unlink(self):
        c = Complaint.objects.create(complainant=self.bina, subject="s", description="d", community=self.comm)
        self.client.login(username="mgr", password="pw12345")
        r = self.client.post(reverse("feedback:complaint_detail", args=[c.pk]), {"status": "in_review", "manager_note": "Looking"})
        self.assertEqual(r.status_code, 302)
        c.refresh_from_db()
        self.assertEqual((c.status, c.manager_note), ("in_review", "Looking"))
        self.client.post(reverse("dashboard:manager_item_unlink", args=[self.comm.pk, self.paid_item.pk]))
        self.assertFalse(self.paid_item.communities.filter(pk=self.comm.pk).exists())

    def test_manager_activity_includes_ex_members(self):
        req = self.make_request(self.paid_item)
        Membership.objects.filter(user=self.bina).update(status="removed")
        self.client.login(username="mgr", password="pw12345")
        r = self.client.get(reverse("dashboard:manager_community", args=[self.comm.pk]))
        self.assertIn(req, list(r.context["activity"]))

    def test_complaint_form_selectors_and_community_autolink(self):
        req = self.make_request(self.paid_item)
        self.client.login(username="bina", password="pw12345")
        r = self.client.get(reverse("feedback:complaint_new"), {"request": req.pk})
        self.assertEqual(r.context["form"].initial["community"], self.comm.pk)
        r = self.client.post(reverse("feedback:complaint_new"), {
            "category": "return", "subject": "x", "description": "y", "request": req.pk, "against_user": self.ravi.pk,
        })
        self.assertEqual(r.status_code, 302)
        c = Complaint.objects.get(subject="x")
        self.assertEqual((c.community, c.request, c.against_user, c.item), (self.comm, req, self.ravi, self.paid_item))
        r = self.client.post(reverse("feedback:complaint_new"), {
            "category": "user", "subject": "z", "description": "y", "against_user": self.bina.pk})
        self.assertEqual(r.status_code, 200)

    def test_admin_can_open_hidden_item_and_inactive_community(self):
        Item.objects.filter(pk=self.paid_item.pk).update(is_hidden=True)
        Community.objects.filter(pk=self.comm.pk).update(is_active=False)
        self.client.login(username="boss", password="pw12345")
        self.assertEqual(self.client.get(reverse("items:detail", args=[self.paid_item.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("communities:detail", args=[self.comm.pk])).status_code, 200)

    def test_category_edit_delete_and_forfeit_card(self):
        self.client.login(username="boss", password="pw12345")
        self.client.post(reverse("dashboard:admin_category_edit", args=[self.cat.pk]), {"name": "Gear", "icon": "bi-tools"})
        self.cat.refresh_from_db()
        self.assertEqual(self.cat.name, "Gear")
        self.client.post(reverse("dashboard:admin_category_delete", args=[self.cat.pk]))
        self.assertTrue(Category.objects.filter(pk=self.cat.pk).exists())  # has items
        empty = Category.objects.create(name="Empty")
        self.client.post(reverse("dashboard:admin_category_delete", args=[empty.pk]))
        self.assertFalse(Category.objects.filter(pk=empty.pk).exists())
        self.assertIn("forfeits", self.client.get(reverse("dashboard:admin_transactions")).context)

    def test_password_change_and_reset_pages(self):
        self.client.login(username="bina", password="pw12345")
        r = self.client.post(reverse("accounts:password_change"), {
            "old_password": "pw12345", "new_password1": "Newpass#9876", "new_password2": "Newpass#9876"})
        self.assertRedirects(r, reverse("accounts:password_change_done"))
        self.client.logout()
        self.assertEqual(self.client.get(reverse("accounts:password_reset")).status_code, 200)
