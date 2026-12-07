# Copyright (c) 2026, GDL and contributors
"""Who raised the orders that were filed before the field filled itself.

GDL, 7 Dec 2026: "So that we can know who all created ko event order."

Requested By is filled from the login as an order saves, but every order
already on the site was left blank - the column they asked for would have
been empty on exactly the records they wanted to read.

The database remembers who created each one. That login's Employee is the
requester. Orders raised by Administrator, or by a login with no Employee of
its own, are left blank rather than guessed at.

`modified` is deliberately not bumped: this is a backfill, not an edit, and
it must not look like somebody touched the order. Submitted and cancelled
orders are filled too - the field is a record of who asked, and leaving it
blank on the older half would defeat the point.
"""

import frappe

from gdl_fleet_extension.gdl_fleet.doctype.movement_order.movement_order import (
	employee_for_user,
)


def execute():
	if not frappe.db.exists("DocType", "Movement Order"):
		return

	orders = frappe.get_all(
		"Movement Order",
		filters={"requested_by": ("is", "not set")},
		fields=["name", "owner"],
	)
	if not orders:
		return

	filled, left = 0, 0
	for order in orders:
		employee = employee_for_user(order.owner)
		if not employee:
			left += 1
			continue
		frappe.db.set_value("Movement Order", order.name, "requested_by", employee,
		                    update_modified=False)
		filled += 1

	frappe.db.commit()
	print(f"  Requested By filled on {filled} order(s); {left} left blank.")
