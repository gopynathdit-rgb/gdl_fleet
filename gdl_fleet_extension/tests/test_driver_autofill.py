# Copyright (c) 2026, GDL and contributors
"""Choosing the vehicle fills the driver, on every form that has both.

GDL: "when i select vehicle need driver and driver by employee automaticly
fill up like onchange function" - "in all form.. do this".

The rule lives in one script, public/js/driver_autofill.js, hooked onto each
of those forms. The browser does the filling, so these read the script and the
doctypes it names: a handler watching a field that does not exist is silent,
which is exactly how Vehicle Log went for months (its vehicle is hrms'
`license_plate`, not `vehicle`).
"""

import ast
import os
import re

import frappe
from frappe.tests import IntegrationTestCase

import gdl_fleet_extension
from gdl_fleet_extension import hooks

SCRIPT_PATH = "public/js/driver_autofill.js"
SCRIPT = os.path.join(os.path.dirname(gdl_fleet_extension.__file__),
                      *SCRIPT_PATH.split("/"))


def script():
	with open(SCRIPT, encoding="utf-8") as f:
		return f.read()


def registered_forms() -> dict[str, dict]:
	"""The FORMS table out of the script, as Python."""
	body = script()
	table = body[body.index("const FORMS = {"):]
	table = table[table.index("{"):table.index("};") + 1]
	table = re.sub(r"(\w+):", r'"\1":', table)          # js keys -> json keys
	return ast.literal_eval(table)


class TestEveryFormWithAVehicleAndADriverIsCovered(IntegrationTestCase):
	def test_the_script_is_hooked_onto_each_one(self):
		for doctype in registered_forms():
			with self.subTest(doctype=doctype):
				hooked = hooks.doctype_js.get(doctype)
				if not isinstance(hooked, list):
					hooked = [hooked]
				self.assertIn(SCRIPT_PATH, hooked,
				              f"{doctype} never loads the script")

	def test_no_such_form_was_left_out(self):
		"""Any fleet form with both a Vehicle and a Driver should be in it.

		Only GDL's own module, plus the standard Vehicle Log the fleet uses.
		Delivery Note carries a driver too, but that is erpnext's dispatch
		note and no part of what GDL asked for here.
		"""
		# Driver Assignment is where the pairing is made in the first place.
		# Filling its driver from itself would be circular.
		covered = set(registered_forms()) | {"Driver Assignment"}
		ours = frappe.get_all("DocType", pluck="name",
		                      filters={"istable": 0, "module": "GDL Fleet"})
		for doctype in [*ours, "Vehicle Log"]:
			meta = frappe.get_meta(doctype)
			if not meta.get("fields", {"options": "Vehicle", "fieldtype": "Link"}):
				continue
			if not meta.get("fields", {"options": "Driver", "fieldtype": "Link"}):
				continue
			with self.subTest(doctype=doctype):
				self.assertIn(doctype, covered,
				              f"{doctype} has a vehicle and a driver but is left out")


class TestTheFieldsItWatchesExist(IntegrationTestCase):
	"""A handler on a fieldname that is not there never fires and says nothing."""

	def test_the_vehicle_field_is_real_and_links_to_vehicle(self):
		for doctype, cfg in registered_forms().items():
			with self.subTest(doctype=doctype):
				field = frappe.get_meta(doctype).get_field(cfg["vehicle_field"])
				self.assertIsNotNone(
					field, f"{doctype} has no field {cfg['vehicle_field']}")
				self.assertEqual(field.options, "Vehicle")

	def test_the_date_fields_are_real_dates(self):
		for doctype, cfg in registered_forms().items():
			for fieldname in cfg["date_fields"]:
				with self.subTest(doctype=doctype, field=fieldname):
					field = frappe.get_meta(doctype).get_field(fieldname)
					self.assertIsNotNone(
						field, f"{doctype} has no field {fieldname}")
					self.assertIn(field.fieldtype, ("Date", "Datetime"))

	def test_each_one_has_the_driver_it_fills(self):
		for doctype in registered_forms():
			with self.subTest(doctype=doctype):
				field = frappe.get_meta(doctype).get_field("driver")
				self.assertIsNotNone(field, f"{doctype} has no driver field")
				self.assertEqual(field.options, "Driver")


class TestWhatTheScriptDoes(IntegrationTestCase):
	def test_it_asks_the_server_for_the_active_driver(self):
		self.assertIn("get_active_driver", script(),
		              "the form never looks the driver up")

	def test_it_does_not_overwrite_a_driver_already_chosen(self):
		self.assertIn("frm.doc.driver", script(),
		              "the form would overwrite a driver somebody picked")

	def test_it_registers_itself_only_once(self):
		"""It is hooked onto five forms, so it is served more than once."""
		self.assertIn("driver_autofill_registered", script())

	def test_the_endpoint_it_calls_is_whitelisted(self):
		"""Otherwise every one of these forms fails with a permission error."""
		from gdl_fleet_extension.gdl_fleet.doctype.driver_assignment.driver_assignment import (
			get_active_driver,
		)

		self.assertIn(get_active_driver, frappe.whitelisted)


class TestTheDriversEmployeeComesWithThem(IntegrationTestCase):
	"""GDL asked for the driver's employee too. Where a form records it, it is
	a fetch_from on the Driver master, so setting the driver brings it."""

	def test_it_is_fetched_from_the_driver(self):
		for doctype in registered_forms():
			field = frappe.get_meta(doctype).get_field("driver_employee")
			if not field:
				continue
			with self.subTest(doctype=doctype):
				self.assertEqual(field.fetch_from, "driver.employee")
				self.assertTrue(field.read_only, "it is derived, not keyed")
