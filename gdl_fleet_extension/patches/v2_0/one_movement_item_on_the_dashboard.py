# Copyright (c) 2026, GDL and contributors
"""The last place the old request still showed: a card on the Fleet page.

GDL, 7 Dec 2026: "I asked u to make all same but in one item."

The menu had been down to one entry for a while, but "Requests Awaiting a
Manager" was still counting Movement Order Requests in Pending Review - the
one visible trace of the two-form era on the GDL Fleet page.

setup/dashboard.create_number_cards() only ever CREATES, so an installed site
would have kept the old card forever. This renames it in place and repoints
it at the orders now sitting in Pending Approval, which is the same question
asked of the one form that remains.

The Movement Order Request doctype, its records and its report are untouched.
"""

import frappe

OLD = "Requests Awaiting a Manager"
NEW = "Orders Awaiting Approval"
FILTERS = '[["Movement Order","workflow_state","=","Pending Approval",false]]'


def execute():
	if frappe.db.exists("Number Card", OLD) and not frappe.db.exists("Number Card", NEW):
		# frappe.rename_doc is the thin wrapper in frappe/__init__.py - it has
		# no ignore_permissions of its own, so the flag is set around the call.
		frappe.flags.ignore_permissions = True
		try:
			frappe.rename_doc("Number Card", OLD, NEW, force=True, show_alert=False)
		finally:
			frappe.flags.ignore_permissions = False

	if frappe.db.exists("Number Card", NEW):
		card = frappe.get_doc("Number Card", NEW)
		card.label = NEW
		card.document_type = "Movement Order"
		card.filters_json = FILTERS
		card.flags.ignore_permissions = True
		card.save()

	# The rename does NOT reach this row. It is a child of Workspace, and it
	# is left pointing at a card that no longer exists - which then refuses
	# every later save of the workspace, migrate included.
	stale = frappe.db.sql(
		"""update `tabWorkspace Number Card`
		   set number_card_name = %s
		   where number_card_name = %s""",
		(NEW, OLD),
	)

	frappe.clear_cache()
	frappe.db.commit()
	print(f"  '{OLD}' is now '{NEW}' and counts Movement Orders.")
