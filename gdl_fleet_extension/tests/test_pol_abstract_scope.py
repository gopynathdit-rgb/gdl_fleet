# Copyright (c) 2026, GDL and contributors
"""A driver sees their own fuel abstracts, not everybody's.

GDL, 8 Dec 2026, with one open under a driver's login: "why this pol
Apstrack show this driver?" - Fleet Driver carries write on POL Abstract and
must, but nothing scoped the list, so every driver could read every abstract
on the site. There was one record on the server at the time, which hid it.
"""

import frappe
from frappe.tests import IntegrationTestCase

from gdl_fleet_extension.overrides import pol_abstract as scope

DOCTYPE = "POL Abstract"


def a_login(roles):
	email = f"gdl-pol-{frappe.generate_hash(length=6)}@example.com"
	missing = [r for r in roles if not frappe.db.exists("Role", r)]
	if missing:
		return None
	doc = frappe.get_doc({
		"doctype": "User", "email": email, "first_name": "GDL POL Test",
		"send_welcome_email": 0, "roles": [{"role": r} for r in roles],
	})
	doc.flags.ignore_permissions = True
	doc.insert()
	return email


def a_driver_record(user, name=None):
	doc = frappe.get_doc({
		"doctype": "Driver",
		"full_name": name or f"GDL POL Driver {frappe.generate_hash(length=5)}",
		"status": "Active", "user": user,
		"license_number": frappe.generate_hash(length=8),
	})
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


class TestWhoIsNarrowed(IntegrationTestCase):
	def test_a_driver_is(self):
		user = a_login(["Fleet Driver"])
		if not user:
			self.skipTest("Fleet Driver role is not on this site")
		self.assertTrue(scope.is_a_driver_only(user))

	def test_a_driver_who_also_holds_a_plain_read_role_still_is(self):
		"""Fleet User is held alongside driving all over this site. Treating
		it as supervision would have made the whole rule a no-op."""
		user = a_login(["Fleet Driver", "Fleet User"])
		if not user:
			self.skipTest("fleet roles are not on this site")
		self.assertTrue(scope.is_a_driver_only(user))

	def test_an_administrator_is_not(self):
		user = a_login(["Fleet Driver", "Fleet Administrator"])
		if not user:
			self.skipTest("fleet roles are not on this site")
		self.assertFalse(scope.is_a_driver_only(user))

	def test_somebody_who_does_not_drive_is_not(self):
		user = a_login(["Fleet User"])
		if not user:
			self.skipTest("Fleet User role is not on this site")
		self.assertFalse(scope.is_a_driver_only(user))

	def test_the_administrator_account_is_never_narrowed(self):
		self.assertEqual(scope.get_permission_query_conditions("Administrator"), "")


class TestWhatTheListObeys(IntegrationTestCase):
	def setUp(self):
		self.user = a_login(["Fleet Driver"])
		if not self.user:
			self.skipTest("Fleet Driver role is not on this site")

	def test_a_supervisor_gets_no_narrowing_at_all(self):
		boss = a_login(["Fleet Administrator"])
		if not boss:
			self.skipTest("Fleet Administrator role is not on this site")
		self.assertEqual(scope.get_permission_query_conditions(boss), "")

	def test_a_driver_gets_their_own_name_and_their_own_records(self):
		driver = a_driver_record(self.user)
		condition = scope.get_permission_query_conditions(self.user)
		self.assertIn("owner", condition)
		self.assertIn(driver, condition)

	def test_a_driver_login_with_no_driver_record_keeps_what_they_raised(self):
		condition = scope.get_permission_query_conditions(self.user)
		self.assertIn("owner", condition)
		self.assertNotIn(" in (", condition)

	def test_the_condition_is_valid_sql(self):
		"""A query condition that does not parse takes the whole list down,
		and nothing short of running it proves that it does."""
		a_driver_record(self.user)
		frappe.set_user(self.user)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.get_all(DOCTYPE, fields=["name", "driver"], limit_page_length=5)


class TestWhatATypedUrlObeys(IntegrationTestCase):
	def setUp(self):
		self.user = a_login(["Fleet Driver"])
		if not self.user:
			self.skipTest("Fleet Driver role is not on this site")
		self.driver = a_driver_record(self.user)

	def test_an_abstract_naming_them_is_theirs(self):
		doc = frappe._dict(name="POL-1", driver=self.driver, owner="someone@else")
		self.assertTrue(scope.has_permission(doc, "read", self.user))

	def test_one_they_raised_is_theirs(self):
		doc = frappe._dict(name="POL-2", driver="Another Driver", owner=self.user)
		self.assertTrue(scope.has_permission(doc, "read", self.user))

	def test_somebody_elses_is_refused(self):
		doc = frappe._dict(name="POL-3", driver="Another Driver", owner="someone@else")
		self.assertFalse(scope.has_permission(doc, "read", self.user))

	def test_a_blank_form_is_allowed(self):
		"""It is nobody's until it is saved, and the driver is the one
		filling it in."""
		self.assertTrue(scope.has_permission(frappe._dict(), "create", self.user))

	def test_a_supervisor_may_open_anything(self):
		boss = a_login(["Fleet Manager"])
		if not boss:
			self.skipTest("Fleet Manager role is not on this site")
		doc = frappe._dict(name="POL-4", driver="Another Driver", owner="someone@else")
		self.assertTrue(scope.has_permission(doc, "read", boss))


class TestItIsWiredIn(IntegrationTestCase):
	def test_the_list_condition(self):
		hooks = frappe.get_hooks("permission_query_conditions").get(DOCTYPE) or []
		self.assertIn(
			"gdl_fleet_extension.overrides.pol_abstract.get_permission_query_conditions",
			hooks)

	def test_the_record_check(self):
		hooks = frappe.get_hooks("has_permission").get(DOCTYPE) or []
		self.assertIn(
			"gdl_fleet_extension.overrides.pol_abstract.has_permission", hooks)
