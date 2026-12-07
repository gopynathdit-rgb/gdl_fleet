# Copyright (c) 2026, GDL and contributors
"""Hand the Movement Order layout back to the app.

GDL, 7 Dec 2026: "Make better UI. I have changed few."

The few were made through Customize Form, which writes a `field_order`
Property Setter on the DocType. That beats the layout shipped in the app
file, so the tidy-up would have been invisible on the server: the form kept
an empty column under Journey, Usage sitting in the driver section, and
seven fields stacked in the first column.

The row is UPDATED, not deleted, and the order it held is printed as this
runs so it can be read back out of the migrate log. Customize Form still
works exactly as before - the next change made there wins again.
"""

import json
import os

import frappe

DOCTYPE = "Movement Order"


def execute():
	if not frappe.db.exists("DocType", DOCTYPE):
		return

	name = frappe.db.get_value(
		"Property Setter",
		{"doc_type": DOCTYPE, "property": "field_order", "doctype_or_field": "DocType"},
		"name",
	)
	if not name:
		return

	was = frappe.db.get_value("Property Setter", name, "value")

	# Read the order from the app file, NOT from the meta: meta applies this
	# very Property Setter (frappe/model/meta.py, sort_fields), so asking it
	# would hand the customised order straight back.
	path = os.path.join(
		frappe.get_app_path("gdl_fleet_extension"),
		"gdl_fleet", "doctype", "movement_order", "movement_order.json")
	with open(path, encoding="utf-8") as f:
		app_order = json.load(f)["field_order"]

	frappe.db.set_value("Property Setter", name, "value", frappe.as_json(app_order))
	frappe.clear_cache(doctype=DOCTYPE)
	frappe.db.commit()
	print(f"  {DOCTYPE} layout now comes from the app. It was: {was}")
