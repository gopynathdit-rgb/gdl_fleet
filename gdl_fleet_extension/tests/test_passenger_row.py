# Copyright (c) 2026, GDL and contributors
"""The Passengers / Officials row.

GDL, 8 Dec 2026, over a row that read "Ngawang Norbu" in Name and "Ngawang
Norbu" again in Employee: "Here, is it possible to remove the NAme. And when
we select the Employee, the Designation and contact no to be shown".

So the grid asks for the Employee and shows what follows from it. Name stays
on the row - a passenger with no Employee record still has to be nameable -
but it is filled in and off the grid, and the rule that a row must say who is
travelling moved off the field and onto the two forms that carry the table.
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, nowdate

from gdl_fleet_extension.tests.test_movement_order_request import new_booking
from gdl_fleet_extension.tests.test_vehicle_extension import TEST_TYPE, new_vehicle

CHILD = "Movement Order Passenger"


def a_company():
	"""Whatever company this site has - the fixture needs one, not a named one."""
	return frappe.db.get_value("Company", {}, "name")


def a_designation(label="GDL Test Officer"):
	if not frappe.db.exists("Designation", label):
		frappe.get_doc({"doctype": "Designation", "designation_name": label}).insert(
			ignore_permissions=True)
	return label


def a_travelling_employee(designation=None, cell="17112233"):
	"""An Employee carrying the two things the row is supposed to show."""
	doc = frappe.get_doc({
		"doctype": "Employee",
		"first_name": f"GDLPax {frappe.generate_hash(length=5)}",
		"company": a_company(), "date_of_birth": "1990-01-01",
		"date_of_joining": "2020-01-01", "gender": "Male", "status": "Active",
		"designation": a_designation(designation) if designation else a_designation(),
		"cell_number": cell,
	})
	doc.flags.ignore_permissions = True
	doc.flags.ignore_mandatory = True
	doc.insert()
	return doc


class TestTheGrid(IntegrationTestCase):
	def columns(self):
		return [f.fieldname for f in frappe.get_meta(CHILD).fields if f.in_list_view]

	def test_the_name_column_is_gone(self):
		self.assertNotIn("passenger_name", self.columns(),
		                 "Name is still a column of its own next to Employee")

	def test_what_is_left_is_the_employee_and_what_follows_from_it(self):
		self.assertEqual(self.columns(), ["employee", "designation", "contact_no"])

	def test_the_name_is_still_on_the_row(self):
		"""Off the grid, not removed - someone with no Employee record is
		still a passenger, and the printed order needs a name for them."""
		self.assertIsNotNone(frappe.get_meta(CHILD).get_field("passenger_name"))

	def test_the_name_is_no_longer_demanded_field_by_field(self):
		"""reqd on a column nobody can see would be an error with nowhere to
		point. The rule is validate_passenger_rows now."""
		self.assertFalse(frappe.get_meta(CHILD).get_field("passenger_name").reqd)


class TestWhatTheEmployeeBringsWithIt(IntegrationTestCase):
	def field(self, fieldname):
		return frappe.get_meta(CHILD).get_field(fieldname)

	def test_each_one_is_fetched_from_the_employee(self):
		for fieldname, source in (
			("passenger_name", "employee.employee_name"),
			("designation", "employee.designation"),
			("contact_no", "employee.cell_number"),
		):
			self.assertEqual(self.field(fieldname).fetch_from, source,
			                 f"{fieldname} is not filled from the Employee")

	def test_none_of_them_is_locked(self):
		"""fetch_if_empty leaves the box typeable, for the passenger who has
		no Employee record and for a number that differs from the payroll."""
		for fieldname in ("passenger_name", "designation", "contact_no"):
			self.assertTrue(self.field(fieldname).fetch_if_empty,
			                f"{fieldname} would be read-only")

	def test_choosing_the_employee_fills_all_three(self):
		employee = a_travelling_employee()
		request = new_booking()
		request.append("passengers", {"employee": employee.name})
		request.flags.ignore_permissions = True
		request.insert()

		row = request.passengers[0]
		self.assertEqual(row.passenger_name, employee.employee_name)
		self.assertEqual(row.designation, employee.designation)
		self.assertEqual(row.contact_no, employee.cell_number)

	def test_a_number_someone_typed_is_not_overwritten(self):
		employee = a_travelling_employee(cell="17112233")
		request = new_booking()
		request.append("passengers",
		               {"employee": employee.name, "contact_no": "17990000"})
		request.flags.ignore_permissions = True
		request.insert()
		self.assertEqual(request.passengers[0].contact_no, "17990000")


class TestARowStillHasToSayWho(IntegrationTestCase):
	def test_a_passenger_with_no_employee_record_is_fine(self):
		request = new_booking()
		request.append("passengers", {"passenger_name": "Visiting Auditor"})
		request.flags.ignore_permissions = True
		request.insert()
		self.assertEqual(request.passengers[0].passenger_name, "Visiting Auditor")

	def test_an_empty_row_is_refused_on_the_request(self):
		request = new_booking()
		request.append("passengers", {})
		request.flags.ignore_permissions = True
		self.assertRaises(frappe.ValidationError, request.insert)

	def test_an_empty_row_is_refused_on_the_order(self):
		"""The order lost its mandatory column too, so it needs the rule as
		much as the request does."""
		vehicle = new_vehicle(vehicle_type=TEST_TYPE)
		vehicle.flags.ignore_permissions = True
		vehicle.insert()
		driver = frappe.get_doc({
			"doctype": "Driver", "full_name": "GDLPax Driver",
			"status": "Active", "license_number": frappe.generate_hash(length=8),
		})
		driver.flags.ignore_permissions = True
		driver.insert()

		order = frappe.get_doc({
			"doctype": "Movement Order", "vehicle": vehicle.name,
			"driver": driver.name,
			"departure_datetime": add_to_date(nowdate(), days=2, as_string=True) + " 08:00:00",
			"expected_return": add_to_date(nowdate(), days=2, as_string=True) + " 17:00:00",
			"purpose": "Audit visit", "destination": "Gedu",
		})
		order.append("passengers", {})
		order.flags.ignore_permissions = True
		self.assertRaises(frappe.ValidationError, order.insert)
