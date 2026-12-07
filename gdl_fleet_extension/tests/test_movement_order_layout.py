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


class TestEverySectionIsWorthTheRoomItTakes(IntegrationTestCase):
	"""GDL, 7 Dec 2026: "Make better UI. I have changed few."

	Their few had been made through Customize Form and left the form with an
	empty column under Journey, Usage stranded in the driver section, and
	seven fields stacked in the first column while two others ran short.
	"""

	def sections(self):
		"""The file as columns: [(section label, [[field, ...], ...]), ...]."""
		path = os.path.join(
			frappe.get_app_path("gdl_fleet_extension"),
			"gdl_fleet", "doctype", "movement_order", "movement_order.json")
		with open(path, encoding="utf-8") as f:
			doc = json.load(f)
		kind = {f["fieldname"]: f["fieldtype"] for f in doc["fields"]}
		label = {f["fieldname"]: f.get("label") or "" for f in doc["fields"]}

		out, section, columns = [], "(top)", [[]]
		for fieldname in doc["field_order"]:
			fieldtype = kind[fieldname]
			if fieldtype == "Section Break":
				out.append((section, columns))
				section, columns = label[fieldname], [[]]
			elif fieldtype == "Column Break":
				columns.append([])
			else:
				columns[-1].append(fieldname)
		out.append((section, columns))
		return out

	def test_no_column_is_left_empty(self):
		for section, columns in self.sections():
			for index, column in enumerate(columns, start=1):
				with self.subTest(section=section, column=index):
					self.assertTrue(
						column, f"column {index} of '{section}' is a blank gap")

	def test_no_column_is_left_carrying_the_section_alone(self):
		"""One column holding everything is the three-column layout undone."""
		for section, columns in self.sections():
			if len(columns) < 2:
				continue  # a single-column section is a deliberate choice
			longest = max(len(c) for c in columns)
			total = sum(len(c) for c in columns)
			with self.subTest(section=section):
				self.assertLessEqual(
					longest, total - len(columns) + 2,
					f"'{section}' is lopsided: {[len(c) for c in columns]}")

	def test_the_check_sits_with_what_it_fills(self):
		order = field_order()
		self.assertLess(order.index("check_availability"), order.index("col_driver_1"))
		self.assertGreater(order.index("check_availability"),
		                   order.index("sec_driver_detail"))

	def test_the_rarely_used_sections_start_folded(self):
		meta = frappe.get_meta(DOCTYPE)
		for fieldname in ("sec_dimensions", "sec_pax"):
			with self.subTest(section=fieldname):
				self.assertTrue(meta.get_field(fieldname).collapsible,
				                "it costs three rows of height on every form")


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

	def test_the_list_is_kept_to_what_a_screen_shows(self):
		"""GDL chose MO No, Requested By, Date, Vehicle, Status, then asked
		for the Requisition Date beside them.

		The ID and the status indicator are drawn by frappe itself, so five
		fields fill a six-column list - which is all frappe shows below a
		1920px screen. One more and the number is squeezed back to
		"MO-2026-0", which is how this started.
		"""
		columns = [df.fieldname for df in frappe.get_meta(DOCTYPE).fields
		           if df.in_list_view]
		self.assertEqual(
			sorted(columns),
			["departure_datetime", "requested_by", "requisition_date",
			 "status", "vehicle"])
		self.assertLessEqual(len(columns), 5,
		                     "a sixth field pushes the MO number off a laptop")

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


class TestTheRequisitionDate(IntegrationTestCase):
	"""GDL, 7 Dec 2026: "Can u show the Requisition date in here."

	The list had the departure, which is when the vehicle leaves, and
	nothing for when the order was asked for.
	"""

	def test_it_is_a_column(self):
		self.assertTrue(
			frappe.get_meta(DOCTYPE).get_field("requisition_date").in_list_view)

	def test_it_cannot_be_typed(self):
		self.assertTrue(
			frappe.get_meta(DOCTYPE).get_field("requisition_date").read_only)

	def test_it_is_stamped_as_the_order_is_raised(self):
		from frappe.utils import nowdate

		from gdl_fleet_extension.tests.test_request_then_assign import a_request

		order = a_request()
		order.flags.ignore_permissions = True
		order.insert()
		self.assertEqual(str(order.requisition_date), nowdate())

	def test_it_is_not_the_departure(self):
		"""An order raised today for a trip next week keeps today."""
		from frappe.utils import nowdate

		from gdl_fleet_extension.tests.test_request_then_assign import a_request

		order = a_request()
		order.flags.ignore_permissions = True
		order.insert()
		self.assertNotEqual(str(order.requisition_date),
		                    str(order.departure_datetime)[:10])
		self.assertEqual(str(order.requisition_date), nowdate())

	def test_a_saved_date_survives_a_later_edit(self):
		from gdl_fleet_extension.tests.test_request_then_assign import a_request

		order = a_request()
		order.flags.ignore_permissions = True
		order.insert()
		frappe.db.set_value(DOCTYPE, order.name, "requisition_date", "2026-01-02",
		                    update_modified=False)
		order.reload()
		order.purpose = "Changed later"
		order.save()
		self.assertEqual(str(order.requisition_date), "2026-01-02")

	def test_the_backfill_reads_the_creation_date(self):
		from gdl_fleet_extension.patches.v2_0 import backfill_requisition_date
		from gdl_fleet_extension.tests.test_request_then_assign import a_request

		order = a_request()
		order.flags.ignore_permissions = True
		order.insert()
		frappe.db.set_value(DOCTYPE, order.name, "requisition_date", None,
		                    update_modified=False)

		backfill_requisition_date.execute()

		self.assertEqual(
			str(frappe.db.get_value(DOCTYPE, order.name, "requisition_date")),
			str(frappe.utils.getdate(order.creation)))
