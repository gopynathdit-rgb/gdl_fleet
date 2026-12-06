# Copyright (c) 2026, GDL and contributors
"""Asking for a vehicle, and being given one.

GDL, 6 Dec 2026: "When driver request, they should give the details like date,
return date, location and all. The approved will assign the Vehicle and
confirm it. And they can created the Movement order form. Keep it similar to
previous one. IN MO"

That was the Movement Order Request's shape: the requester gives the schedule
and the journey, and the vehicle is filled in by whoever approves. With the
two menus merged it happens on the Movement Order itself, so:

  * a requester may raise one, which they could not before - they had read
    and nothing else;
  * Vehicle is no longer demanded up front, only by the time it is approved;
  * Vehicle and Driver sit at permlevel 1, so a requester cannot help
    themselves to one, exactly as the request's allocation fields did.
"""

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, nowdate

from gdl_fleet_extension.tests.test_movement_order_request import make_vehicle_type
from gdl_fleet_extension.tests.test_vehicle_extension import new_vehicle

ASSIGNERS = ("Fleet Administrator", "Fleet Approver", "Fleet Manager", "System Manager")


def a_request(**kwargs):
	"""What a requester can actually say: when, from where, to where, why."""
	values = {
		"doctype": "Movement Order",
		"departure_datetime": add_to_date(nowdate(), days=9, as_string=True) + " 08:00:00",
		"expected_return": add_to_date(nowdate(), days=9, as_string=True) + " 17:00:00",
		"from_location": "Head Office", "destination": "Phuentsholing",
		"purpose": "Collect spares", "usage_type": "Official", "priority": "Routine",
	}
	values.update(kwargs)
	return frappe.get_doc(values)


class TestTheVehicleIsNotDemandedUpFront(IntegrationTestCase):
	def test_vehicle_is_not_mandatory_on_the_form(self):
		"""It was reqd, which left a requester unable to ask for one without
		first naming the one they wanted."""
		self.assertFalse(frappe.get_meta("Movement Order").get_field("vehicle").reqd)

	def test_an_order_can_be_raised_with_no_vehicle(self):
		order = a_request()
		order.insert()
		self.assertIsNone(order.vehicle)
		self.assertEqual(order.status, "Draft")

	def test_and_sent_for_approval_with_no_vehicle(self):
		order = a_request()
		order.insert()
		apply_workflow(order, "Submit for Approval")
		order.reload()
		self.assertEqual(order.status, "Pending Approval")
		self.assertIsNone(order.vehicle)

	def test_but_not_approved_without_one(self):
		order = a_request()
		order.insert()
		apply_workflow(order, "Submit for Approval")
		with self.assertRaises(frappe.ValidationError) as caught:
			apply_workflow(order.reload(), "Approve")
		self.assertIn("Vehicle", str(caught.exception))

	def test_approved_once_the_vehicle_is_assigned(self):
		make_vehicle_type()
		vehicle = new_vehicle()
		vehicle.insert()

		order = a_request()
		order.insert()
		apply_workflow(order, "Submit for Approval")

		order.reload()
		order.vehicle = vehicle.name
		order.save()
		apply_workflow(order.reload(), "Approve")

		order.reload()
		self.assertEqual(order.status, "Approved")
		self.assertEqual(order.vehicle, vehicle.name)
		self.assertEqual(order.docstatus, 1)

	def test_a_submitted_order_cannot_have_its_vehicle_taken_away(self):
		make_vehicle_type()
		vehicle = new_vehicle()
		vehicle.insert()

		order = a_request(vehicle=vehicle.name)
		order.insert()
		apply_workflow(order, "Submit for Approval")
		apply_workflow(order.reload(), "Approve")

		order.reload()
		order.vehicle = None
		self.assertRaises(frappe.ValidationError, order.save)


class TestTheVehicleIsTheApproversToGive(IntegrationTestCase):
	"""permlevel 1, as the request's own allocation fields were."""

	def test_vehicle_and_driver_sit_above_the_requester(self):
		meta = frappe.get_meta("Movement Order")
		for fieldname in ("vehicle", "driver"):
			with self.subTest(field=fieldname):
				self.assertEqual(meta.get_field(fieldname).permlevel, 1)

	def perms(self, role, permlevel):
		rows = [p for p in frappe.get_meta("Movement Order").permissions
		        if p.role == role and (p.permlevel or 0) == permlevel]
		return rows[0] if rows else None

	def test_a_requester_may_raise_an_order(self):
		"""They held read and nothing else, so there was nowhere to ask."""
		row = self.perms("Fleet User", 0)
		self.assertIsNotNone(row, "Fleet User has no row on Movement Order")
		self.assertTrue(row.create, "a requester cannot raise one")
		self.assertTrue(row.write, "a requester cannot fill one in")

	def test_but_may_not_assign_a_vehicle(self):
		row = self.perms("Fleet User", 1)
		self.assertIsNotNone(row, "the fields would be invisible to a requester")
		self.assertTrue(row.read, "a requester cannot see what they were given")
		self.assertFalse(row.write, "a requester could assign their own vehicle")

	def test_nor_submit_it_themselves(self):
		self.assertFalse(self.perms("Fleet User", 0).submit)

	def test_the_roles_that_approve_can_assign(self):
		for role in ASSIGNERS:
			with self.subTest(role=role):
				row = self.perms(role, 1)
				self.assertIsNotNone(row, f"{role} cannot see the vehicle field")
				self.assertTrue(row.write, f"{role} cannot assign a vehicle")
