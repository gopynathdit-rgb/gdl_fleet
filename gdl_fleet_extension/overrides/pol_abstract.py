# Copyright (c) 2026, GDL and contributors
"""Who may read a fuel abstract.

GDL, 8 Dec 2026, with a POL Abstract sitting in the list under a driver's
login: "why this pol Apstrack show this driver?"

Because Fleet Driver carries read, write, create and submit on POL Abstract,
and has to - the driver is the person who fills the abstract in. What was
missing was the limit. Nothing scoped the list, so every driver could read
every abstract on the site: other depots' fuel figures, other people's
amounts, the lot. One record in the list hid that. Fifty would not have.

A driver now sees the abstracts they are named on and the ones they raised.
Anyone supervising fuel rather than recording it - Fleet Administrator, Fleet
Manager, Fleet HR Approver, System Manager - sees everything, exactly as
before: approving a figure means being able to compare it with the others.

Both halves are needed. The query condition is what the LIST obeys; the
permission check is what a typed URL obeys, and without it the list would be
narrowed while the records stayed one guessed name away.
"""

import frappe

DOCTYPE = "POL Abstract"
DRIVER_ROLE = "Fleet Driver"
# Roles that oversee fuel rather than record it. Fleet User is not among them:
# it is a plain read role held alongside driving, and a driver who also holds
# it is still a driver.
SUPERVISING_ROLES = (
	"Fleet Administrator",
	"Fleet Manager",
	"Fleet HR Approver",
	"System Manager",
)


def is_a_driver_only(user) -> bool:
	roles = set(frappe.get_roles(user))
	if DRIVER_ROLE not in roles:
		return False
	return not roles.intersection(SUPERVISING_ROLES)


def drivers_behind(user) -> list[str]:
	"""The Driver records that are this login.

	Driver.user is filled from the employee's own login and erpnext keeps it
	unique, so this is normally one name - but it is read as a list, because
	a site that has split a person across two driver records should not have
	half their fuel disappear.
	"""
	return frappe.get_all("Driver", filters={"user": user}, pluck="name")


def get_permission_query_conditions(user=None, doctype=None):
	"""What the list obeys. An empty string means no narrowing at all."""
	user = user or frappe.session.user
	if user == "Administrator" or not is_a_driver_only(user):
		return ""

	mine = f"`tab{DOCTYPE}`.owner = {frappe.db.escape(user)}"
	drivers = drivers_behind(user)
	if not drivers:
		# A driver login with no Driver record behind it. They keep what they
		# raised; they were never named on anything else.
		return f"({mine})"

	named = ", ".join(frappe.db.escape(d) for d in drivers)
	return f"({mine} or `tab{DOCTYPE}`.driver in ({named}))"


def has_permission(doc, ptype="read", user=None):
	"""The same rule where the list is not the way in."""
	user = user or frappe.session.user
	if user == "Administrator" or not is_a_driver_only(user):
		return True

	# A blank form is nobody's yet; the record it becomes will be theirs.
	if not doc or not doc.get("name"):
		return True

	if doc.get("owner") == user:
		return True
	return doc.get("driver") in drivers_behind(user)
