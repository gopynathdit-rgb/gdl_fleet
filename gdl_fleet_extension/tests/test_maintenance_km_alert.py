# Copyright (c) 2026, GDL and contributors
"""The service-due alert on the odometer, not just the calendar.

A service falls due on whichever comes first, date or distance - the due list
has read both since Phase 7. The alerts only ever read the date, because
frappe's Notification engine has no distance event, so a bus that ran out its
5,000 km interval long before its six-month date sat on the report with
nobody told. GDL, 8 Dec 2026: "yes do the KM alert also".

These tests hold the new daily job: it speaks for the distance half, it stays
quiet where the date alert already speaks, and it says a thing once.
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate
from frappe.utils.user import get_users_with_role

from gdl_fleet_extension.tests.test_periodic_scheduling import a_rule
from gdl_fleet_extension.tests.test_vehicle_extension import new_vehicle
from gdl_fleet_extension.utils import maintenance_alerts

FAR_OFF = 365


def a_user_holding(role):
	"""Somebody has to be on the distribution list for it to be sent."""
	if not frappe.db.exists("Role", role):
		return None
	email = f"gdl-km-{frappe.scrub(role)}@example.com"
	if not frappe.db.exists("User", email):
		user = frappe.get_doc({
			"doctype": "User", "email": email, "first_name": "GDL KM Test",
			"send_welcome_email": 0, "roles": [{"role": role}],
		})
		user.flags.ignore_permissions = True
		user.insert()
	return email


class KMAlert(IntegrationTestCase):
	def setUp(self):
		self.rule = a_rule()
		if not self.rule:
			self.skipTest("no maintenance rule with both intervals on this site")
		self.vehicle = new_vehicle(last_odometer=10000)
		self.vehicle.flags.ignore_permissions = True
		self.vehicle.insert()

	def service(self, next_due_odometer, next_due_date=None):
		doc = frappe.get_doc({
			"doctype": "Asset Maintenance Log",
			"vehicle": self.vehicle.name,
			"maintenance_status": "Completed",
			"completion_date": nowdate(),
			"odometer": 10000,
			"service_items": [{"service_item": self.rule.service_item,
			                   "qty": 1, "cost": 100}],
		})
		doc.flags.ignore_permissions = True
		doc.insert()
		doc.submit()
		doc.db_set("next_due_odometer", next_due_odometer, update_modified=False)
		doc.db_set("next_due_date", next_due_date or add_days(nowdate(), FAR_OFF),
		           update_modified=False)
		return doc

	def alerts(self):
		return frappe.get_all(
			"Notification Log",
			filters={"document_type": "Vehicle", "document_name": self.vehicle.name},
			fields=["name", "subject", "for_user"])

	def picked_up(self):
		return [r["vehicle"] for r in maintenance_alerts.rows_the_date_alert_misses()]


class TestWhatTheJobPicksUp(KMAlert):
	def test_the_odometer_is_near_the_threshold_and_the_date_is_not(self):
		self.service(next_due_odometer=10200)
		self.assertIn(self.vehicle.name, self.picked_up())

	def test_a_vehicle_with_room_left_on_both_is_ignored(self):
		self.service(next_due_odometer=99999)
		self.assertNotIn(self.vehicle.name, self.picked_up())

	def test_a_vehicle_the_date_alert_already_covers_is_left_to_it(self):
		"""Due on both halves. The Days Before notification speaks for this
		one, and a second line in kilometres is the noise GDL just had
		cleared off the bell."""
		self.service(next_due_odometer=10200, next_due_date=nowdate())
		self.assertNotIn(self.vehicle.name, self.picked_up())

	def test_a_disposed_vehicle_is_not_announced(self):
		self.service(next_due_odometer=10200)
		frappe.db.set_value("Vehicle", self.vehicle.name, "vehicle_status",
		                    "Disposed", update_modified=False)
		self.assertNotIn(self.vehicle.name, self.picked_up())


class TestWhatIsSent(KMAlert):
	def test_the_vehicle_and_the_threshold_are_in_the_line(self):
		if not a_user_holding(maintenance_alerts.DUE_ROLE):
			self.skipTest("no Fleet Maintenance User role on this site")
		self.service(next_due_odometer=10200)
		maintenance_alerts.daily_service_due_by_distance()

		sent = self.alerts()
		self.assertTrue(sent, "nothing was filed for a vehicle due on distance")
		self.assertIn("10200", sent[0]["subject"])
		self.assertIn(self.vehicle.name, sent[0]["subject"])

	def test_a_vehicle_past_its_threshold_is_called_overdue(self):
		if not a_user_holding(maintenance_alerts.OVERDUE_ROLE):
			self.skipTest("no Fleet Manager role on this site")
		self.service(next_due_odometer=9000)
		maintenance_alerts.daily_service_due_by_distance()

		sent = self.alerts()
		self.assertTrue(sent)
		self.assertIn("OVERDUE", sent[0]["subject"])

	def test_due_goes_to_maintenance_and_overdue_to_the_manager(self):
		"""Following the date pair rather than inventing a setting."""
		if not (a_user_holding(maintenance_alerts.DUE_ROLE)
		        and a_user_holding(maintenance_alerts.OVERDUE_ROLE)):
			self.skipTest("fleet roles are not on this site")
		self.service(next_due_odometer=10200)
		maintenance_alerts.daily_service_due_by_distance()

		expected = set(get_users_with_role(maintenance_alerts.DUE_ROLE))
		self.assertTrue({r["for_user"] for r in self.alerts()} <= expected)

	def test_it_is_not_repeated_every_morning(self):
		if not a_user_holding(maintenance_alerts.DUE_ROLE):
			self.skipTest("no Fleet Maintenance User role on this site")
		self.service(next_due_odometer=10200)
		maintenance_alerts.daily_service_due_by_distance()
		maintenance_alerts.daily_service_due_by_distance()

		subjects = [r["subject"] for r in self.alerts()]
		self.assertEqual(len(subjects), len(set(subjects)),
		                 "the same line was filed twice")

	def test_the_subject_holds_still_as_the_vehicle_runs(self):
		"""The distance still to run falls every time a log is entered. A
		subject that moved with it would slip past the de-duplication and
		alert every morning until the service was done."""
		self.service(next_due_odometer=10200)
		before = self.my_row()
		subject = maintenance_alerts.alert_for(before)["subject"]

		frappe.db.set_value("Vehicle", self.vehicle.name, "last_odometer",
		                    10150, update_modified=False)
		after = self.my_row()

		self.assertNotEqual(before["km_remaining"], after["km_remaining"],
		                    "the fixture did not actually move the vehicle")
		self.assertEqual(maintenance_alerts.alert_for(after)["subject"], subject)

	def my_row(self):
		return next(r for r in maintenance_alerts.rows_the_date_alert_misses()
		            if r["vehicle"] == self.vehicle.name)


class TestItRunsOnItsOwn(IntegrationTestCase):
	def test_the_daily_scheduler_calls_it(self):
		daily = frappe.get_hooks("scheduler_events").get("daily") or []
		self.assertIn(
			"gdl_fleet_extension.utils.maintenance_alerts.daily_service_due_by_distance",
			daily)
