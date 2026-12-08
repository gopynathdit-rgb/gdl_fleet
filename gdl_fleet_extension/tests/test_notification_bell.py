# Copyright (c) 2026, GDL and contributors
"""What the notification bell is allowed to carry.

GDL, 8 Dec 2026, with the panel open over the Fleet workspace: "all these
notifications were coming. can u restrict to only Fleet transactions." The
lines they ringed were "Report Asset Depreciation Ledger is ready" and two of
"Report Stock Balance is ready" - a background report announcing itself to
whoever pressed the button.

These tests hold two edges. One: that line is dropped. Two: everything a
person actually has to answer still arrives, including from modules that are
nothing to do with fleet - the bell is one inbox per user, and silencing HR or
Accounts in it would lose real approvals.
"""

import frappe
from frappe.tests import IntegrationTestCase

from gdl_fleet_extension.overrides.notification_log import is_report_chatter


def bell(**values):
	"""File a notification the way its producer does, and say if it stuck."""
	subject = "GDL bell test " + frappe.generate_hash(length=10)
	doc = frappe.get_doc({
		"doctype": "Notification Log",
		"subject": subject,
		"for_user": "Administrator",
		"type": "Alert",
		**values,
	})
	doc.insert(ignore_permissions=True)
	return bool(frappe.db.exists("Notification Log", {"subject": subject}))


class TestTheReportChatterIsDropped(IntegrationTestCase):
	def test_a_finished_report_does_not_reach_the_bell(self):
		self.assertFalse(
			bell(document_type="Report", document_name="Stock Balance"),
			"'Report ... is ready' was filed again")

	def test_nor_does_one_that_failed(self):
		"""Same shape, same producer - see frappe's notify_report_status."""
		self.assertFalse(
			bell(document_type="Report", document_name="Asset Depreciation Ledger"))

	def test_the_rule_matches_what_frappe_actually_writes(self):
		"""The guard is pinned to the producer, not to the wording.

		notify_report_status builds the row itself; if frappe ever files it
		against something other than the Report, this fails rather than
		quietly letting the chatter back in.
		"""
		import inspect

		from frappe.core.doctype.prepared_report import prepared_report

		source = inspect.getsource(prepared_report.notify_report_status)
		self.assertIn('"document_type": "Report"', source)
		self.assertIn('"type": "Alert"', source)


class TestRealWorkStillArrives(IntegrationTestCase):
	def test_a_movement_order_waiting_on_someone(self):
		self.assertTrue(
			bell(document_type="Movement Order", document_name="MO-2026-00012"),
			"the fleet alert GDL wants is gone too")

	def test_another_module_is_not_silenced(self):
		"""Nearly every GDL account holds a fleet role, so a fleet-only bell
		would have taken leave and invoice approvals with it."""
		self.assertTrue(bell(document_type="User", document_name="Administrator"))

	def test_the_csv_download_is_left_alone(self):
		"""Filed against the File. The link it carries is the only place that
		download exists, so the notification IS the delivery."""
		self.assertTrue(bell(document_type="File", document_name="nonexistent-file"))

	def test_a_notification_with_no_document_behind_it(self):
		self.assertTrue(bell())


class TestTheGuardItself(IntegrationTestCase):
	def test_it_reads_both_fields(self):
		self.assertTrue(is_report_chatter(
			frappe._dict(document_type="Report", type="Alert")))
		self.assertFalse(is_report_chatter(
			frappe._dict(document_type="Report", type="Share")))
		self.assertFalse(is_report_chatter(
			frappe._dict(document_type="Movement Order", type="Alert")))

	def test_the_override_is_wired_in(self):
		wired = frappe.get_hooks("override_doctype_class").get("Notification Log") or []
		self.assertIn(
			"gdl_fleet_extension.overrides.notification_log.GDLNotificationLog", wired)
