# Copyright (c) 2026, GDL and contributors
"""Five columns on the Movement Order list, so the MO number fits.

GDL, 7 Dec 2026: "I asked u to show the movement order no also in list."

It was showing, squeezed to "MO-2026-0" behind nine columns. The staging site
had six; the server had eleven, because someone had added more through
Customize Form, and a Property Setter beats the doctype file. The file is
down to four fields now (the ID and the status indicator make five), and this
turns off the rest.

The Property Setters are set to 0, NOT deleted. Whoever added those columns
can switch them back on from Customize Form, and nothing else they
customised is touched.
"""

import frappe

DOCTYPE = "Movement Order"
KEEP = {"vehicle", "departure_datetime", "requested_by", "status"}


def execute():
	if not frappe.db.exists("DocType", DOCTYPE):
		return

	turned_off = []
	for ps in frappe.get_all(
		"Property Setter",
		filters={"doc_type": DOCTYPE, "property": "in_list_view"},
		fields=["name", "field_name", "value"],
	):
		if ps.field_name in KEEP or str(ps.value) in ("0", "None", ""):
			continue
		frappe.db.set_value("Property Setter", ps.name, "value", "0",
		                    update_modified=False)
		turned_off.append(ps.field_name)

	if turned_off:
		frappe.clear_cache(doctype=DOCTYPE)
		frappe.db.commit()
		print(f"  off the {DOCTYPE} list: {', '.join(sorted(turned_off))}")
