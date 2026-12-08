# Copyright (c) 2026, GDL and contributors
"""Requisition Date on the Movement Order list GDL actually looks at.

GDL, 8 Dec 2026: "add Requisition date in here. in MO", with the list open
and no such column on it - although the field was shipped with in_list_view
the day before.

in_list_view was never going to reach that screen. Once anyone arranges the
columns through List Settings, frappe saves the whole set as a List View
Settings record and builds the list from that alone; the doctype's flags, and
the Property Setters over them, stop being read. These tests hold the patch
that adds the column to the saved set without disturbing GDL's own.
"""

import json

import frappe
from frappe.tests import IntegrationTestCase

from gdl_fleet_extension.patches.v2_0 import requisition_date_onto_the_saved_list as patch

DOCTYPE = "Movement Order"
ARRANGED = [
	{"fieldname": "vehicle", "label": "Vehicle", "width": 150},
	{"fieldname": "status_field", "label": "Status", "width": 80},
	{"fieldname": "requested_by", "label": "Requested By"},
	{"fieldname": "departure_datetime", "label": "Departure Date & Time"},
	{"fieldname": "destination", "label": "Destination"},
]


class SavedArrangement(IntegrationTestCase):
	"""Puts a saved column set on the site, and takes it off again."""

	def arrange(self, columns):
		if frappe.db.exists("List View Settings", DOCTYPE):
			before = frappe.db.get_value("List View Settings", DOCTYPE, "fields")
			self.addCleanup(
				frappe.db.set_value, "List View Settings", DOCTYPE, "fields",
				before, update_modified=False)
			doc = frappe.get_doc("List View Settings", DOCTYPE)
		else:
			doc = frappe.get_doc({"doctype": "List View Settings", "name": DOCTYPE})
			doc.flags.ignore_permissions = True
			doc.insert()
			self.addCleanup(
				frappe.delete_doc, "List View Settings", DOCTYPE,
				force=True, ignore_permissions=True)
		doc.fields = json.dumps(columns)
		doc.flags.ignore_permissions = True
		doc.save()
		return doc

	def saved_columns(self):
		return [
			c["fieldname"]
			for c in json.loads(frappe.db.get_value("List View Settings", DOCTYPE, "fields"))
		]


class TestTheColumnIsAdded(SavedArrangement):
	def test_it_lands_beside_who_asked(self):
		self.arrange(ARRANGED)
		patch.execute()
		columns = self.saved_columns()
		self.assertEqual(columns[columns.index("requested_by") + 1], "requisition_date")

	def test_nothing_of_gdls_own_is_moved_or_dropped(self):
		self.arrange(ARRANGED)
		patch.execute()
		kept = [c for c in self.saved_columns() if c != "requisition_date"]
		self.assertEqual(kept, [c["fieldname"] for c in ARRANGED])

	def test_the_column_carries_the_fields_label(self):
		self.arrange(ARRANGED)
		patch.execute()
		saved = json.loads(frappe.db.get_value("List View Settings", DOCTYPE, "fields"))
		column = next(c for c in saved if c["fieldname"] == "requisition_date")
		self.assertEqual(column["label"],
		                 frappe.get_meta(DOCTYPE).get_label("requisition_date"))

	def test_a_second_run_does_not_add_it_twice(self):
		self.arrange(ARRANGED)
		patch.execute()
		patch.execute()
		self.assertEqual(self.saved_columns().count("requisition_date"), 1)

	def test_an_arrangement_that_already_has_it_is_untouched(self):
		already = [*ARRANGED, {"fieldname": "requisition_date", "label": "Requisition Date"}]
		self.arrange(already)
		patch.execute()
		self.assertEqual(self.saved_columns(), [c["fieldname"] for c in already])


class TestASiteThatNeverArrangedItsColumns(SavedArrangement):
	def test_the_patch_leaves_it_alone(self):
		"""in_list_view already shows the column there, so there is nothing
		to write - and writing would invent an arrangement nobody made."""
		if frappe.db.exists("List View Settings", DOCTYPE):
			restore = frappe.get_doc("List View Settings", DOCTYPE).as_dict()
			self.addCleanup(self.put_back, restore)
			frappe.delete_doc("List View Settings", DOCTYPE,
			                  force=True, ignore_permissions=True)

		patch.execute()
		self.assertFalse(frappe.db.exists("List View Settings", DOCTYPE))

	@staticmethod
	def put_back(values):
		if frappe.db.exists("List View Settings", DOCTYPE):
			return
		doc = frappe.get_doc(values)
		doc.flags.ignore_permissions = True
		doc.insert(set_name=DOCTYPE)

	def test_the_field_is_a_list_column_in_the_app(self):
		field = frappe.get_meta(DOCTYPE).get_field("requisition_date")
		self.assertTrue(field.in_list_view)
