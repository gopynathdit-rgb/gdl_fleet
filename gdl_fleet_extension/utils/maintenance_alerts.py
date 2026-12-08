# Copyright (c) 2026, GDL and contributors
"""The distance half of the service-due alert.

GDL, 8 Dec 2026: "yes do the KM alert also".

A service falls due on whichever comes first, a date or an odometer reading -
utils/maintenance.py has combined the two since Phase 7, and the Service Due
report reads both. The alerts did not. "Maintenance Due" and "Maintenance
Overdue" are frappe Notifications of the Days Before / Days After kind, and
that engine only knows dates: there is no distance event to subscribe to. So a
bus that burned through its 5,000 km interval weeks before its six-month date
sat on the report with nobody told.

This is the missing event, raised by the daily scheduler. It covers only what
the date alert cannot see - a row due on distance whose date has not come up
yet - so nothing is announced twice.

Recipients follow the existing alerts rather than inventing a setting: due
goes to the Fleet Maintenance User, overdue to the Fleet Manager, exactly as
setup/notifications.py sends the date pair.
"""

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils import cint, get_url_to_form
from frappe.utils.user import get_users_with_role

from gdl_fleet_extension.utils.maintenance import get_due_maintenance

DUE_ROLE = "Fleet Maintenance User"
OVERDUE_ROLE = "Fleet Manager"

# Repeating the vehicle and the threshold, never the distance still to run:
# the remaining kilometres change every time a log is entered, and a subject
# that moved daily would defeat the de-duplication and alert every morning.
DEDUPE_ON = ["document_type", "document_name", "subject"]


def daily_service_due_by_distance():
	"""Scheduler entry. Returns how many vehicles were announced."""
	sent = 0
	for row in rows_the_date_alert_misses():
		role = OVERDUE_ROLE if row["status"] == "Overdue" else DUE_ROLE
		recipients = get_users_with_role(role)
		if not recipients:
			continue
		enqueue_create_notification(recipients, alert_for(row), dedupe_on=DEDUPE_ON)
		sent += 1
	return sent


def rows_the_date_alert_misses():
	"""Due on the odometer, with the due date still ahead.

	Where both halves have come up the date alert already speaks, and a
	second line saying the same thing in kilometres is the noise GDL asked to
	be rid of on the bell the same week.
	"""
	for row in get_due_maintenance(include_upcoming=1):
		if not row.get("due_by_km") or row.get("due_by_date"):
			continue
		if frappe.db.get_value("Vehicle", row["vehicle"], "vehicle_status") == "Disposed":
			continue
		yield row


def alert_for(row) -> dict:
	vehicle = row["vehicle"]
	threshold = cint(row.get("next_due_odometer"))
	current = cint(row.get("current_odometer"))
	service = row.get("service_item") or row.get("task")

	if row["status"] == "Overdue":
		subject = _("Service OVERDUE on distance: {0} is past {1} km").format(
			vehicle, threshold)
	else:
		subject = _("Service due on distance: {0} reaches {1} km").format(
			vehicle, threshold)

	body = _("Vehicle {0} reads {1} km and is due for service at {2} km.").format(
		vehicle, current, threshold)
	if service:
		body = f"{body} {_('Service: {0}.').format(service)}"

	return {
		"type": "Alert",
		"document_type": "Vehicle",
		"document_name": vehicle,
		"subject": subject,
		"email_content": body,
		"link": get_url_to_form("Vehicle", vehicle),
	}
