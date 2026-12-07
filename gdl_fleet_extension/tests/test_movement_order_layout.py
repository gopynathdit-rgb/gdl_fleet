# Copyright (c) 2026, GDL and contributors
"""Where the fields sit on the Movement Order.

GDL, 7 Dec 2026: "Start date and return date should be together. and There
should be Location from and to."

Both were on the form already - the return date had the odometer wedged
between it and the departure, and the two locations were further down under
Journey, out of sight of the dates they belong with. A requester gives the
window and the journey in one glance now.
"""

import json
import os

import frappe
from frappe.tests import IntegrationTestCase

DOCTYPE = "Movement Order"


def field_order():
	"""Read from the file, not the meta: a stale cache would hide a mistake."""
	path = os.path.join(
		frappe.get_app_path("gdl_fleet_extension"),
		"gdl_fleet", "doctype", "movement_order", "movement_order.json")
	with open(path, encoding="utf-8") as f:
		return json.load(f)["field_order"]


class TestTheOrderOfTheFields(IntegrationTestCase):
	def test_the_return_follows_the_departure(self):
		order = field_order()
		self.assertEqual(
			order[order.index("departure_datetime") + 1], "expected_return",
			"something sits between the two ends of the window")

	def test_the_odometer_is_left_below_them(self):
		"""It is filled as the vehicle leaves, long after the dates."""
		order = field_order()
		self.assertGreater(order.index("departure_odometer"),
		                   order.index("expected_return"))

	def test_both_locations_are_up_with_the_dates(self):
		"""Up in the head block - above the driver section, not under Journey."""
		order = field_order()
		head_ends = order.index("sec_driver_detail")
		for fieldname in ("from_location", "destination"):
			self.assertLess(order.index(fieldname), head_ends,
			                f"{fieldname} is still buried below the head")

	def test_they_read_as_from_and_to(self):
		labels = {df.fieldname: df.label for df in frappe.get_meta(DOCTYPE).fields}
		self.assertEqual(labels["from_location"], "From Location")
		self.assertEqual(labels["destination"], "To Location")

	def test_every_field_is_laid_out_once(self):
		order = field_order()
		self.assertEqual(len(order), len(set(order)))


class TestTheRequesterIsNotAsked(IntegrationTestCase):
	"""GDL, 7 Dec 2026: "why Request by showing in driver login dont need
	that its automaticly fill that"."""

	def test_requested_by_cannot_be_typed(self):
		self.assertTrue(frappe.get_meta(DOCTYPE).get_field("requested_by").read_only)

	def test_it_is_off_the_form_until_it_holds_someone(self):
		self.assertEqual(
			frappe.get_meta(DOCTYPE).get_field("requested_by").depends_on,
			"eval:doc.requested_by")

	def test_it_is_filled_from_whoever_saves_it(self):
		from gdl_fleet_extension.gdl_fleet.doctype.movement_order.movement_order import (
			employee_for_user,
		)
		from gdl_fleet_extension.tests.test_request_then_assign import a_request

		employee = frappe.get_all(
			"Employee", filters={"status": "Active"}, limit=1, pluck="name")
		if not employee:
			self.skipTest("no Employee on this site to stand behind a login")
		employee = frappe.get_doc("Employee", employee[0])
		user = employee.user_id
		if not user or user == "Administrator":
			self.skipTest("that Employee has no login of its own")

		self.assertEqual(employee_for_user(user), employee.name)

		frappe.set_user(user)
		try:
			order = a_request()
			order.flags.ignore_permissions = True
			order.insert()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(order.requested_by, employee.name)

	def test_administrator_leaves_it_blank_rather_than_guessing(self):
		from gdl_fleet_extension.gdl_fleet.doctype.movement_order.movement_order import (
			employee_for_user,
		)
		self.assertIsNone(employee_for_user("Administrator"))


class TestTheListSaysWhichOrderAndWhose(IntegrationTestCase):
	"""GDL, 7 Dec 2026: "I asked u to show the movement order no also in
	list. So that we can know who all created ko event order."

	The list was titled by `vehicle`, which was readable only while a vehicle
	was demanded up front. Once the approver became the one to assign it, a
	new order had nothing to show - a row with no title at all.
	"""

	def test_the_list_is_titled_by_the_order_number(self):
		self.assertFalse(frappe.get_meta(DOCTYPE).title_field,
		                 "a title field hides the MO number behind it")

	def test_the_list_is_kept_to_five_columns(self):
		"""GDL chose the set: MO No, Requested By, Date, Vehicle, Status.

		The ID and the status indicator are drawn by frappe itself, so four
		fields carry it. More than that and the number is squeezed to
		"MO-2026-0" - which is how this started.
		"""
		columns = [df.fieldname for df in frappe.get_meta(DOCTYPE).fields
		           if df.in_list_view]
		self.assertEqual(sorted(columns),
		                 ["departure_datetime", "requested_by", "status", "vehicle"])

	def test_the_requester_is_a_column(self):
		self.assertTrue(
			frappe.get_meta(DOCTYPE).get_field("requested_by").in_list_view,
			"the list does not say who raised the order")

	def test_the_requester_can_be_searched_for(self):
		self.assertIn("requested_by", frappe.get_meta(DOCTYPE).search_fields or "")


class TestTheOlderOrdersAreFilledIn(IntegrationTestCase):
	"""The backfill behind the Requested By column.

	Without it the column GDL asked for would be empty on exactly the records
	they wanted to read - everything raised before the field filled itself.
	"""

	def an_employee_with_a_login(self):
		for name in frappe.get_all("Employee", filters={"status": "Active"}, pluck="name"):
			user = frappe.db.get_value("Employee", name, "user_id")
			if user and user != "Administrator":
				others = frappe.get_all("Employee",
				                        filters={"user_id": user, "status": "Active"})
				if len(others) == 1:
					return name, user
		self.skipTest("no Active Employee with a login of its own on this site")

	def test_it_fills_from_whoever_created_the_order(self):
		from gdl_fleet_extension.patches.v2_0 import backfill_movement_order_requester
		from gdl_fleet_extension.tests.test_request_then_assign import a_request

		employee, user = self.an_employee_with_a_login()

		frappe.set_user(user)
		try:
			order = a_request()
			order.flags.ignore_permissions = True
			order.insert()
		finally:
			frappe.set_user("Administrator")

		# As an order filed before the field filled itself.
		frappe.db.set_value("Movement Order", order.name, "requested_by", None,
		                    update_modified=False)

		backfill_movement_order_requester.execute()

		self.assertEqual(
			frappe.db.get_value("Movement Order", order.name, "requested_by"),
			employee)

	def test_it_leaves_administrator_alone(self):
		from gdl_fleet_extension.patches.v2_0 import backfill_movement_order_requester
		from gdl_fleet_extension.tests.test_request_then_assign import a_request

		order = a_request()
		order.flags.ignore_permissions = True
		order.insert()
		frappe.db.set_value("Movement Order", order.name, "requested_by", None,
		                    update_modified=False)
		frappe.db.set_value("Movement Order", order.name, "owner", "Administrator",
		                    update_modified=False)

		backfill_movement_order_requester.execute()

		self.assertIsNone(
			frappe.db.get_value("Movement Order", order.name, "requested_by"),
			"Administrator has no Employee - it should have been left blank")
