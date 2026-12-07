# Copyright (c) 2026, GDL and contributors
"""What each fleet list shows without anyone configuring it.

GDL: "add ... site and Default vehicle field need to be add then In Driver
Assignment, Can u add Site, and To Date also. Can u add Location to Renewal
Register also, and Movement Order request, Movement Order".
"""

import frappe
from frappe.tests import IntegrationTestCase

# doctype -> the fields GDL asked to see in the list
ASKED_FOR = {
	"Driver": ["site", "default_vehicle"],
	"Driver Assignment": ["location", "to_date"],
	"Renewal Register": ["location"],
	"Movement Order Request": ["site"],
	# "Movement Order": ["site"] - asked for earlier, taken off again on
	# 7 Dec 2026. Nine columns had squeezed the MO number down to
	# "MO-2026-0", and GDL chose the five that stay: the number, Requested
	# By, the departure, the vehicle and the status. Location is still a
	# filter on the list and still on the form.
	"Vehicle": ["site"],
}

# frappe shows this many columns before the rest need the list's own
# settings menu - 4 under 1366px, 6 to 1920px, 10 above (list_view.js).
COLUMNS_ON_A_MEDIUM_SCREEN = 6


class TestFleetListColumns(IntegrationTestCase):
	def columns(self, doctype):
		return [f.fieldname for f in frappe.get_meta(doctype).fields if f.in_list_view]

	def test_every_asked_for_field_is_in_the_list(self):
		for doctype, fieldnames in ASKED_FOR.items():
			shown = self.columns(doctype)
			for fieldname in fieldnames:
				with self.subTest(doctype=doctype, field=fieldname):
					self.assertIn(fieldname, shown)

	def test_the_fields_exist_on_the_doctype(self):
		"""An in_list_view flag on a field that is not there shows nothing."""
		for doctype, fieldnames in ASKED_FOR.items():
			meta = frappe.get_meta(doctype)
			for fieldname in fieldnames:
				with self.subTest(doctype=doctype, field=fieldname):
					self.assertIsNotNone(meta.get_field(fieldname))

	def test_what_asked_for_lands_inside_the_visible_six(self):
		"""Columns past the limit are dropped silently, so a field asked for
		must be early enough to survive on an ordinary screen."""
		for doctype, fieldnames in ASKED_FOR.items():
			visible = self.columns(doctype)[:COLUMNS_ON_A_MEDIUM_SCREEN]
			for fieldname in fieldnames:
				with self.subTest(doctype=doctype, field=fieldname):
					self.assertIn(
						fieldname, visible,
						f"{doctype}.{fieldname} is column "
						f"{self.columns(doctype).index(fieldname) + 1} and "
						f"would be cut off below a 1920px screen")


class TestTheVehicleListFitsOnScreen(IntegrationTestCase):
	"""The Vehicle list already declared seven columns before Site was asked
	for, and frappe shows six - so it would have been added and never seen.
	"""

	def columns(self):
		return [f.fieldname for f in frappe.get_meta("Vehicle").fields if f.in_list_view]

	def test_it_declares_no_more_than_a_screen_can_show(self):
		shown = self.columns()
		self.assertLessEqual(
			len(shown), COLUMNS_ON_A_MEDIUM_SCREEN,
			f"the Vehicle list declares {len(shown)} columns; the ones past "
			f"{COLUMNS_ON_A_MEDIUM_SCREEN} are dropped without a word")

	def test_nothing_behind_a_permission_level_takes_a_column(self):
		"""vehicle_value is permlevel 1 - most users cannot read it, so it
		would occupy a column showing them nothing."""
		meta = frappe.get_meta("Vehicle")
		for fieldname in self.columns():
			with self.subTest(field=fieldname):
				self.assertEqual(meta.get_field(fieldname).permlevel, 0)
