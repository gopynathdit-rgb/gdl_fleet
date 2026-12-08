# Copyright (c) 2026, GDL and contributors
"""Clears the "Report X is ready" lines already sitting in people's bells.

From today they are no longer written (overrides/notification_log.py). The ones
filed before that would have stayed in the panel for 180 days, which is the
whole of what GDL asked to be rid of, so they go now.

Only notifications raised BY a finished background report are touched - the
ones frappe files against document_type "Report". No order, request, mention or
assignment is in that set, and the reports themselves are untouched: this is
the "the job finished" line, not the output.
"""

import frappe


def execute():
	rows = frappe.get_all(
		"Notification Log",
		filters={"document_type": "Report", "type": "Alert"},
		pluck="name",
	)
	if not rows:
		return

	frappe.db.delete("Notification Log", {"document_type": "Report", "type": "Alert"})
	frappe.db.commit()
	print(f"  Cleared {len(rows)} report-ready notification(s) from the bell.")
