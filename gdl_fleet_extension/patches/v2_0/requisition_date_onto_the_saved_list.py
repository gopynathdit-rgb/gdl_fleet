# Copyright (c) 2026, GDL and contributors
"""Puts Requisition Date on the Movement Order list that GDL actually sees.

The field was added with in_list_view on 7 Dec, and the column still did not
appear. GDL, 8 Dec 2026: "add Requisition date in here. in MO".

in_list_view was never going to reach that screen. Once anyone arranges the
columns through List Settings, frappe stores the whole set as a List View
Settings record and reads the list from that alone - the doctype's own
in_list_view flags, and the Property Setters over them, stop being consulted.
The server has such a record, with eleven columns in it.

So the column is inserted into that record instead, right after Requested By,
where the date of the ask sits next to who asked. Nothing else in GDL's
arrangement is moved or dropped - the other ten columns are theirs.

Sites with no saved arrangement need nothing: in_list_view already shows it.
"""

import json

import frappe

DOCTYPE = "Movement Order"
FIELDNAME = "requisition_date"
AFTER = "requested_by"


def execute():
	if not frappe.db.exists("List View Settings", DOCTYPE):
		return

	settings = frappe.get_doc("List View Settings", DOCTYPE)
	try:
		columns = json.loads(settings.fields or "[]")
	except ValueError:
		return
	if not isinstance(columns, list) or not columns:
		return

	if any(c.get("fieldname") == FIELDNAME for c in columns if isinstance(c, dict)):
		return

	label = frappe.get_meta(DOCTYPE).get_label(FIELDNAME)
	column = {"fieldname": FIELDNAME, "label": label}

	at = next(
		(i + 1 for i, c in enumerate(columns)
		 if isinstance(c, dict) and c.get("fieldname") == AFTER),
		len(columns),
	)
	columns.insert(at, column)

	settings.fields = json.dumps(columns)
	settings.flags.ignore_permissions = True
	settings.save()
	frappe.db.commit()
	print(f"  {label} added to the {DOCTYPE} list, at column {at + 1}.")
