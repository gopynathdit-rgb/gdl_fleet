# Copyright (c) 2026, GDL and contributors
"""The bell carries work to do, not "your report finished".

GDL, 8 Dec 2026, pointing at the notification panel open over the Fleet
workspace: "all these notifications were coming. can u restrict to only Fleet
transactions."

What was piling up there was not another module's work. It was Prepared Report
telling whoever pressed the button that Stock Balance had finished building -
twice in one afternoon, plus Asset Depreciation Ledger. Nobody acts on those.
The report page already refreshes itself the moment the job lands (frappe
publishes `report_processed` to the same user from notify_report_status), so
the alert reaches a screen that has already updated itself.

Dropped before it is written, rather than filtered on the way out. The unread
badge is a plain db.count in bootinfo, which no read-side filter reaches - hide
the rows and the bell would keep a dot over an empty list.

Everything a person has to answer still arrives, whichever module raises it: a
Movement Order awaiting approval, a leave application, a shared document.
"""

import frappe

from frappe.desk.doctype.notification_log.notification_log import NotificationLog


class GDLNotificationLog(NotificationLog):
	def insert(self, *args, **kwargs):
		if is_report_chatter(self):
			return self
		return super().insert(*args, **kwargs)


def is_report_chatter(doc) -> bool:
	"""A finished background report announcing itself to the owner.

	Both the success and the failure line carry document_type "Report" - see
	frappe's notify_report_status, which is the only producer that does.

	The CSV one is deliberately left alone: it is filed against the File, and
	the link it carries is the only place that download exists.
	"""
	return doc.get("document_type") == "Report" and doc.get("type") == "Alert"
