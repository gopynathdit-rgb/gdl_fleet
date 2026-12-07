# Copyright (c) 2026, GDL and contributors
"""The day each order already on the site was raised.

GDL, 7 Dec 2026, pointing at the Movement Order list: "Can u show the
Requisition date in here."

New orders stamp it as they save. The ones already filed would have shown an
empty column - which is the half of the list they actually wanted to read -
so the date they were created answers for them.

`modified` is left alone: this is a backfill, not an edit.
"""

import frappe


def execute():
	if not frappe.db.exists("DocType", "Movement Order"):
		return
	if not frappe.db.has_column("Movement Order", "requisition_date"):
		return

	rows = frappe.get_all(
		"Movement Order",
		filters={"requisition_date": ("is", "not set")},
		fields=["name", "creation"],
	)
	for row in rows:
		frappe.db.set_value("Movement Order", row.name, "requisition_date",
		                    frappe.utils.getdate(row.creation),
		                    update_modified=False)

	if rows:
		frappe.db.commit()
		print(f"  Requisition Date filled on {len(rows)} order(s).")
