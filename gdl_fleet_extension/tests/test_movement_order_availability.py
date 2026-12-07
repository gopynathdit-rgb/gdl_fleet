# Copyright (c) 2026, GDL and contributors
"""Choosing the vehicle on a Movement Order.

GDL, once the two menus became one and the order is where a vehicle is
actually picked:

  "available vehicles should be filtered according to the selected
   location/site. Required Vehicle Type to be kept optional. Even if its
   selected, all the vehicles show when we click on Check Availability.
   Could select others also this done?"

So: the location narrows the list, the type does not. The type says what was
wanted; it orders the list and marks it, and every other free vehicle is still
there to be taken.
"""

import os
import re

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, nowdate

import gdl_fleet_extension
from gdl_fleet_extension.gdl_fleet.doctype.movement_order_request.movement_order_request import (
	get_available_vehicles,
)
from gdl_fleet_extension.tests.test_driver_assignment import make_driver
from gdl_fleet_extension.tests.test_movement_order_request import make_vehicle_type
from gdl_fleet_extension.tests.test_vehicle_extension import new_vehicle

SCRIPT = os.path.join(os.path.dirname(gdl_fleet_extension.__file__), "gdl_fleet",
                      "doctype", "movement_order", "movement_order.js")


def script() -> str:
	with open(SCRIPT, encoding="utf-8") as f:
		return f.read()


def a_site(name: str) -> str:
	if not frappe.db.exists("Location", name):
		frappe.get_doc({"doctype": "Location", "location_name": name,
		                "is_group": 0}).insert(ignore_permissions=True)
	return name


class TestTheTypeIsAskedForNotImposed(IntegrationTestCase):
	def test_required_vehicle_type_can_be_answered_on_the_order(self):
		"""It used to be read-only - "carried from the request" - and there is
		no second form to carry it from any more."""
		field = frappe.get_meta("Movement Order").get_field("vehicle_type")
		self.assertFalse(field.read_only, "the type cannot be chosen")

	def test_required_vehicle_type_is_optional(self):
		field = frappe.get_meta("Movement Order").get_field("vehicle_type")
		self.assertFalse(field.reqd, "GDL asked for it to be kept optional")

	def test_the_dropdown_does_not_narrow_to_the_type(self):
		"""GDL: "Could select others also"."""
		body = script()
		query = body[body.index('frm.set_query("vehicle"'):]
		query = query[:query.index("}));")]
		self.assertNotIn("vehicle_type", query,
		                 "the type would cut the list down instead of ordering it")

	def test_the_button_asks_for_every_free_vehicle(self):
		body = script()
		call = body[body.index("check_availability(frm)"):]
		call = call[:call.index("\n\t},")]
		self.assertIn("vehicle_type: null", call,
		              "the list would be cut down to the type asked for")

	def test_the_approver_fields_stay_off_a_requester_blank_form(self):
		"""GDL, 7 Dec 2026, on a new order: "these r still showing".

		Vehicle and Driver sit at permlevel 1, and a Fleet User holds read
		there, so they were drawn on the requester's form as two boxes that
		could never be typed into. They are hidden until the approver has
		filled them - then they show, because the requester wants to know
		which vehicle they got.
		"""
		body = script()
		block = body[body.index("function toggle_assigned_fields"):]
		block = block[:block.index("\n}")]
		self.assertIn("!!frm.doc.vehicle || (!!may_assign", block,
		              "vehicle is drawn on a form that cannot fill it")
		self.assertIn('frm.toggle_display("driver", !!may_assign || !!frm.doc.driver)',
		              block, "driver is drawn on a form that cannot fill it")

	def test_the_vehicle_waits_for_the_availability_check(self):
		"""GDL, 7 Dec 2026: "Vehicle will show only after checking
		availability". The field is where the answer lands, so it opens with
		the answer - the approver is not left typing a plate in blind."""
		body = script()
		self.assertIn("frm.__gdl_availability_checked = true;", body,
		              "nothing records that the check was made")
		helper = body[body.index("function toggle_assigned_fields"):]
		helper = helper[:helper.index("\n}")]
		self.assertIn("!!frm.__gdl_availability_checked", helper,
		              "the vehicle field does not wait for the check")

	def test_the_button_is_shown_by_a_permission_check_that_answers(self):
		"""frm.get_perm(level) alone returns nothing - the right is its second
		argument. Asking the wrong way hid the button from approvers too."""
		body = script()
		self.assertIn('get_perm(1, "write")', body)
		self.assertNotIn("get_perm(1) ", body)

	def test_the_list_marks_the_type_that_was_wanted(self):
		self.assertIn("Required type", script(),
		              "nothing tells the chooser which rows match")


class TestTheLocationNarrowsTheList(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_vehicle_type()

	def setUp(self):
		self.here = a_site("GDL Test Depot A")
		self.elsewhere = a_site("GDL Test Depot B")

		self.ours = new_vehicle(site=self.here)
		self.ours.insert()
		self.theirs = new_vehicle(site=self.elsewhere)
		self.theirs.insert()

		self.window = (
			add_to_date(nowdate(), days=3, as_string=True) + " 08:00:00",
			add_to_date(nowdate(), days=3, as_string=True) + " 17:00:00",
		)

	def offered(self, **kwargs) -> set:
		return {v["name"] for v in get_available_vehicles(*self.window, **kwargs)}

	def test_a_location_is_offered_its_own_fleet(self):
		offered = self.offered(site=self.here)
		self.assertIn(self.ours.name, offered)
		self.assertNotIn(self.theirs.name, offered,
		                 "a vehicle from another location was offered")

	def test_the_other_location_likewise(self):
		offered = self.offered(site=self.elsewhere)
		self.assertIn(self.theirs.name, offered)
		self.assertNotIn(self.ours.name, offered)

	def test_no_location_chosen_narrows_nothing(self):
		offered = self.offered()
		self.assertIn(self.ours.name, offered)
		self.assertIn(self.theirs.name, offered)

	def test_the_type_still_narrows_it_when_a_caller_asks(self):
		"""The request form and its tests rely on this; only the order form
		declines to use it."""
		offered = self.offered(site=self.here, vehicle_type=make_vehicle_type())
		self.assertIn(self.ours.name, offered)


class TestAnOrderDoesNotBookAgainstItself(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_vehicle_type()

	def setUp(self):
		self.site = a_site("GDL Test Depot A")
		self.vehicle = new_vehicle(site=self.site)
		self.vehicle.insert()
		self.driver = make_driver(
			f"AV{frappe.generate_hash(length=4)}",
			f"DL-AV-{frappe.generate_hash(length=5)}")
		self.window = (
			add_to_date(nowdate(), days=4, as_string=True) + " 08:00:00",
			add_to_date(nowdate(), days=4, as_string=True) + " 17:00:00",
		)
		self.order = frappe.get_doc({
			"doctype": "Movement Order", "vehicle": self.vehicle.name,
			"driver": self.driver, "site": self.site,
			"departure_datetime": self.window[0],
			"expected_return": self.window[1],
			"purpose": "Site visit", "destination": "Gedu",
		})
		self.order.insert()
		# A draft holds nothing by design; the order occupies the vehicle once
		# it is approved. Set directly, as the conflict tests do.
		self.order.db_set("status", "Approved")

	def test_its_own_vehicle_reads_as_taken_to_everyone_else(self):
		offered = {v["name"] for v in get_available_vehicles(*self.window)}
		self.assertNotIn(self.vehicle.name, offered,
		                 "a vehicle already on an order was offered again")

	def test_but_not_to_the_order_holding_it(self):
		"""Otherwise the form it was chosen on reports it unavailable."""
		offered = {v["name"] for v in
		           get_available_vehicles(*self.window, exclude_order=self.order.name)}
		self.assertIn(self.vehicle.name, offered,
		              "the order counted its own booking against itself")

	def test_the_form_passes_its_own_name(self):
		self.assertIn("exclude_order: frm.doc.name", script())


class TestTheOdometerComesFromTheVehicle(IntegrationTestCase):
	"""GDL, 7 Dec 2026: "When we select the Vehicle, is there a logic to get
	the Odometer here, or we need to fill manually?"

	Vehicle.last_odometer is kept current by every Vehicle Log, so the
	reading is already on the site and nobody should be typing it twice.
	"""

	def handler(self):
		body = script()
		block = body[body.index("\tvehicle(frm) {"):]
		return block[:block.index("\n\t},")]

	def test_the_vehicle_fills_the_reading(self):
		self.assertIn('frappe.db.get_value("Vehicle"', self.handler())
		self.assertIn("last_odometer", self.handler())
		self.assertIn('frm.set_value("departure_odometer"', self.handler())

	def test_it_only_ever_fills_a_blank(self):
		"""A reading somebody typed is theirs. An Int field reads 0 when
		empty, which is falsy, so the same guard covers both."""
		self.assertIn("if (!frm.doc.vehicle || frm.doc.departure_odometer) return;",
		              self.handler())
		self.assertIn("!frm.doc.departure_odometer", self.handler().split("then")[1])

	def test_the_field_the_vehicle_carries_really_exists(self):
		self.assertIsNotNone(frappe.get_meta("Vehicle").get_field("last_odometer"))
