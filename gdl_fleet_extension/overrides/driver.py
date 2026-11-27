# Copyright (c) 2026, GDL and contributors
"""Driver: give the driver their employee's login automatically.

GDL: "Show Employee, site in quick selection. Assign user if employee is
selected."

This runs as a doc_event rather than in the form script because the quick
entry dialog saves straight to the server - a `frappe.ui.form.on` handler
never sees it. The form script in public/js/driver.js does the same thing on
the full form so the field fills in while you watch, instead of appearing
only after a save.
"""

import frappe


def validate(doc, method=None):
	set_user_from_employee(doc)


def set_user_from_employee(doc):
	"""Fill a blank User from the employee's own login.

	Only ever fills a blank. Someone who pointed a driver at a different login
	meant it, and clearing the Employee does not clear the login either - the
	driver would lose their desk access on a careless edit.
	"""
	if doc.get("user") or not doc.get("employee"):
		return

	user_id = frappe.db.get_value("Employee", doc.employee, "user_id")
	if not user_id:
		return

	# erpnext keeps Driver.user unique. Copying a login that another driver
	# already holds would fail the save with a duplicate-entry message that
	# explains nothing, so leave it blank and let the person decide.
	if frappe.db.exists("Driver", {"user": user_id, "name": ("!=", doc.name or "")}):
		return

	doc.user = user_id
