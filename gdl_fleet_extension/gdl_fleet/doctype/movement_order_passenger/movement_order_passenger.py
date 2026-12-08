# Copyright (c) 2026, GDL and contributors
"""A passenger row, shared by the Movement Order and the request behind it."""

import frappe
from frappe import _
from frappe.model.document import Document


class MovementOrderPassenger(Document):
	pass


def validate_passenger_rows(doc):
	"""Every row has to say who is travelling.

	Name was a mandatory column of its own until GDL, 8 Dec 2026, pointed at a
	row that read "Ngawang Norbu" in Name and "Ngawang Norbu" in Employee:
	"is it possible to remove the Name." It is off the grid now and filled
	from the Employee, so the rule it used to carry lives here instead.

	A row is good if it names an Employee - the name, designation and number
	all follow from that - or if someone typed a name for a passenger with no
	Employee record. A row with neither is still refused: it would print as a
	blank line on the order, and an empty seat on a form is worse than no
	line at all.
	"""
	for row in doc.get("passengers") or []:
		if row.get("employee") or (row.get("passenger_name") or "").strip():
			continue
		frappe.throw(
			_("Row {0} in Passengers / Officials is empty. "
			  "Choose the Employee, or type a name for someone who has no "
			  "Employee record, or remove the row.").format(row.idx),
			title=_("Passenger Needs a Name"),
		)
