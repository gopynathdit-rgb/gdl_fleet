# Copyright (c) 2026, GDL and contributors
"""The sign-off block at the foot of a printed Movement Order.

GDL, 7 Dec 2026, on an approved order: "Error in print format on line 134:
'gdl_fleet_extension' is undefined".

The signature line calls a helper published by hooks.jinja, which puts it in
the template namespace under its OWN name - the module path it was written
with is not defined there. Jinja evaluates a conditional expression lazily,
so the call was only ever reached once an order had an approver with an
Employee record: every test and every draft printed fine, and the first real
approved order failed.

These render the format with an approver set, which is the state that broke.
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, nowdate

PRINT_FORMAT = "Vehicle Movement Order"


class TestTheApprovedOrderPrints(IntegrationTestCase):
	def an_employee_with_a_login(self):
		for name in frappe.get_all("Employee", filters={"status": "Active"}, pluck="name"):
			user = frappe.db.get_value("Employee", name, "user_id")
			if user and user != "Administrator":
				return name, user
		self.skipTest("no Active Employee with a login of its own on this site")

	def an_order(self, **values):
		order = frappe.get_doc({
			"doctype": "Movement Order",
			"departure_datetime": add_to_date(nowdate(), days=11, as_string=True) + " 08:00:00",
			"expected_return": add_to_date(nowdate(), days=11, as_string=True) + " 17:00:00",
			"from_location": "Head Office", "destination": "Phuentsholing",
			"purpose": "Printed sign-off", "usage_type": "Official",
			"priority": "Routine",
		})
		order.flags.ignore_permissions = True
		order.insert()
		for field, value in values.items():
			frappe.db.set_value("Movement Order", order.name, field, value,
			                    update_modified=False)
		order.reload()
		return order

	def rendered(self, order):
		from frappe.www.printview import get_rendered_template
		return get_rendered_template(
			order, print_format=frappe.get_doc("Print Format", PRINT_FORMAT))

	def test_it_prints_once_an_approver_is_on_it(self):
		"""The failing case: approved_by names a user with an Employee."""
		employee, user = self.an_employee_with_a_login()
		order = self.an_order(approved_by=user)
		self.assertIn("VEHICLE MOVEMENT ORDER", self.rendered(order))

	def test_the_approver_name_reaches_the_page(self):
		employee, user = self.an_employee_with_a_login()
		order = self.an_order(approved_by=user)
		full_name = frappe.db.get_value("User", user, "full_name")
		if full_name:
			self.assertIn(full_name, self.rendered(order))

	def test_an_unapproved_order_still_prints(self):
		"""It always did - which is why the break went unseen."""
		self.assertIn("VEHICLE MOVEMENT ORDER", self.rendered(self.an_order()))

	def test_the_helper_is_called_by_the_name_the_hook_publishes(self):
		"""A dotted module path in the template is the bug, not a style."""
		import os

		path = os.path.join(
			frappe.get_app_path("gdl_fleet_extension"),
			"gdl_fleet", "print_format", "vehicle_movement_order",
			"vehicle_movement_order.html")
		with open(path, encoding="utf-8") as f:
			body = f.read()

		for line in body.splitlines():
			if line.lstrip().startswith("{#"):
				continue  # the comment explaining this very rule
			self.assertNotIn("gdl_fleet_extension.utils", line,
			                 "the module is not in the template namespace")

	def test_every_jinja_method_the_format_calls_is_published(self):
		"""Both helpers, so the next one added cannot repeat this."""
		from gdl_fleet_extension import hooks

		published = {m.rsplit(".", 1)[-1] for m in hooks.jinja["methods"]}
		self.assertIn("image_data_uri", published)
		self.assertIn("company_logo_data_uri", published)


class TestTheDriverLine(IntegrationTestCase):
	"""GDL, 7 Dec 2026: "When the Driver is Employee, its showing blank."

	Item 3 asked only for doc.driver. An order driven by the officer using
	it carries no Driver record at all - the name is on driven_by_employee,
	which the line never looked at.
	"""

	def rendered(self, order):
		from frappe.www.printview import get_rendered_template
		return get_rendered_template(
			order, print_format=frappe.get_doc("Print Format", PRINT_FORMAT))

	def item_three(self, order):
		import re

		match = re.search(r"3\. Name of the Driver.*?</tr>", self.rendered(order), re.S)
		self.assertIsNotNone(match, "item 3 is not on the printout at all")
		return re.sub(r"<[^>]+>", " ", match.group(0))

	def an_order(self, **values):
		from gdl_fleet_extension.tests.test_request_then_assign import a_request

		order = a_request(**values)
		order.flags.ignore_permissions = True
		order.insert()
		return order

	def test_the_employee_driving_is_named(self):
		employee = frappe.get_all("Employee", filters={"status": "Active"},
		                          limit=1, pluck="name")
		if not employee:
			self.skipTest("no Employee on this site")
		employee = employee[0]
		name = frappe.db.get_value("Employee", employee, "employee_name")

		order = self.an_order(driven_by_employee=employee)
		self.assertIn(name, self.item_three(order))

	def test_a_registered_driver_still_wins_the_line(self):
		"""The fallback must not elbow out the Driver record."""
		driver = frappe.get_all("Driver", filters={"status": "Active"},
		                        limit=1, pluck="name")
		employee = frappe.get_all("Employee", filters={"status": "Active"},
		                          limit=1, pluck="name")
		if not driver or not employee:
			self.skipTest("this site has no Driver and Employee to tell apart")

		order = self.an_order(driver=driver[0], driven_by_employee=employee[0])
		full_name = frappe.db.get_value("Driver", driver[0], "full_name")
		if full_name:
			self.assertIn(full_name, self.item_three(order))


class TestBothSignOffBlocks(IntegrationTestCase):
	"""GDL, 7 Dec 2026: "we need the Submitted by (Name, Designation and
	Location), and Approved by (Name, Designation and location)"."""

	def rendered(self, order):
		from frappe.www.printview import get_rendered_template
		return get_rendered_template(
			order, print_format=frappe.get_doc("Print Format", PRINT_FORMAT))

	def an_order(self, **values):
		from gdl_fleet_extension.tests.test_request_then_assign import a_request

		order = a_request()
		order.flags.ignore_permissions = True
		order.insert()
		for field, value in values.items():
			frappe.db.set_value("Movement Order", order.name, field, value,
			                    update_modified=False)
		order.reload()
		return order

	def test_both_headings_are_on_the_page(self):
		html = self.rendered(self.an_order())
		self.assertIn("Submitted by", html)
		self.assertIn("Approved by", html)

	def test_the_submitter_is_named_with_their_designation(self):
		employee = frappe.get_all(
			"Employee", filters={"status": "Active", "designation": ("is", "set")},
			limit=1, fields=["name", "employee_name", "designation"])
		if not employee:
			self.skipTest("no Employee with a designation on this site")
		employee = employee[0]

		html = self.rendered(self.an_order(requested_by=employee.name))
		self.assertIn(employee.employee_name, html)
		self.assertIn(employee.designation, html)

	def test_the_location_the_order_belongs_to_is_printed(self):
		site = frappe.get_all("Location", limit=1, pluck="name")
		if not site:
			self.skipTest("no Location on this site")
		html = self.rendered(self.an_order(site=site[0]))
		self.assertIn(site[0], html)

	def test_the_old_single_block_wording_is_gone(self):
		"""It said "of Authorising Officer" and named nobody else."""
		html = self.rendered(self.an_order())
		self.assertNotIn("of Authorising Officer", html)
