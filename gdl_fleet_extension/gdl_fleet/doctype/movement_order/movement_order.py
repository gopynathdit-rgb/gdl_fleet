# Copyright (c) 2026, GDL and contributors
"""
Fleet Mgmt.docx sections 4.8 and 4.9 - Movement Order.

Created from an accepted Movement Order Request. The vehicle must be available,
the driver comes from the active Driver Assignment with an authorised override,
and the order is not valid for dispatch until approved through the workflow.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, get_datetime, now_datetime, nowdate

from gdl_fleet_extension.gdl_fleet.doctype.movement_order_passenger.movement_order_passenger import (
	validate_passenger_rows,
)
from gdl_fleet_extension.utils.location_officers import home_site_for_user
from gdl_fleet_extension.utils.odometer import get_last_odometer

# A Movement Order in one of these states occupies the vehicle.
OCCUPYING_STATUSES = ("Approved", "Dispatched")

# Fleet Mgmt.docx 4.1: the vehicle must be Active/Available to be dispatched.
UNAVAILABLE_VEHICLE_STATUSES = ("Under Maintenance", "Unavailable", "Disposed")


class MovementOrder(Document):
	def validate(self):
		self.set_default_dimensions()
		validate_passenger_rows(self)
		self.validate_request_on_save()
		self.validate_schedule()
		self.set_driver_from_assignment()
		self.validate_vehicle_available()
		self.validate_no_overlap()
		self.validate_driver_available()
		self.validate_location_approver()
		self.validate_departure_odometer()
		self.sync_status()
		self.validate_vehicle_assigned()
		self.record_approval()

	def before_update_after_submit(self):
		"""Vehicle and driver may be changed after approval, so re-check then too."""
		self.validate_schedule()
		self.validate_vehicle_available()
		self.validate_no_overlap()
		self.validate_driver_available()
		# The reading is entered at the gate, which is always after approval -
		# so this check only ever runs here in practice.
		self.validate_departure_odometer()
		self.sync_status()
		self.validate_vehicle_assigned()
		self.record_approval()

	def set_default_dimensions(self):
		"""Fill Site and Cost Center on an order that has not said otherwise.

		These used to be typed on the Movement Order Request. With the request
		off the menu an order is usually raised on its own, so the same two
		defaults have to be applied here. Both only ever fill a blank: an order
		raised for another site keeps what was typed, and one built from a
		request keeps what the request carried.
		"""
		if not self.site:
			self.site = home_site_for_user(frappe.session.user)

		if not self.cost_center:
			self.cost_center = default_cost_center()

		if not self.requested_by:
			self.requested_by = employee_for_user(frappe.session.user)

		if not self.requisition_date:
			# The day it was asked for, which is not the day it travels. An
			# order amended months later keeps the date it was raised.
			self.requisition_date = nowdate()

	def record_approval(self):
		"""Remember who approved this order, for the printed sign-off.

		GDL asked the print to carry the approver's name, designation and
		signature. None of that can be worked out at print time: the workflow
		leaves a state behind, not a person. So it is captured the moment the
		order reaches an approved state - which, because approval happens after
		submission, means this has to run from before_update_after_submit too.

		Written once. A later edit by somebody else does not rewrite who
		approved it.
		"""
		if self.status not in ("Approved", "Dispatched", "Completed"):
			return

		if not self.approved_by:
			self.approved_by = frappe.session.user

		if self.approved_by and not self.approved_by_designation:
			self.approved_by_designation = designation_for_user(self.approved_by)

	def validate_departure_odometer(self):
		"""The reading taken as the vehicle leaves.

		Deliberately NOT defaulted from the vehicle. An order is raised before
		the journey, so a figure filled in at that point would be a guess
		printed as a fact - and the printed order carries a ruled space for the
		gate to write the real one. Vehicle Log defaults its start reading
		because that genuinely IS the previous trip's end; this is an
		observation, and there is nothing to observe yet.

		What is checked is the one thing that is certainly wrong: a reading
		below where the vehicle already stands. An odometer does not run
		backwards, so that is a typo or the wrong vehicle.
		"""
		if not self.departure_odometer or not self.vehicle:
			return

		if cint(self.departure_odometer) < 0:
			frappe.throw(_("Departure Odometer cannot be negative."))

		last = get_last_odometer(self.vehicle, include_vehicle_current=True)
		if cint(self.departure_odometer) < cint(last):
			frappe.throw(
				_("Departure Odometer ({0} km) is below this vehicle's last recorded "
				  "reading ({1} km). An odometer does not run backwards - check the "
				  "figure, or that this is the right vehicle.").format(
					cint(self.departure_odometer), cint(last)),
				title=_("Invalid Odometer Reading"),
			)

	def on_cancel(self):
		self.db_set("status", "Cancelled")

	# ------------------------------------------------------------------
	def validate_location_approver(self):
		"""Only this vehicle's location MTO - or the head office MTO - approves.

		Client, 3 Nov 2026: a manager per location, final MTO at head office.
		The approving states differ between the simple and the full chain, so
		this keys off a move INTO any approving state rather than naming one.
		"""
		approving = ("Approved", "Rejected", "Pending FAS", "Pending MTO/CEO")
		if self.workflow_state not in approving:
			return

		before = self.get_doc_before_save()
		if before and before.workflow_state == self.workflow_state:
			return

		from gdl_fleet_extension.utils.location_officers import validate_approver

		site = self.site
		if self.vehicle:
			site = frappe.db.get_value("Vehicle", self.vehicle, "site") or site

		validate_approver(site, doctype=_("This movement order"))

	def validate_schedule(self):
		if not (self.departure_datetime and self.expected_return):
			return
		if get_datetime(self.expected_return) <= get_datetime(self.departure_datetime):
			frappe.throw(
				_("Expected Return must be after the Departure Date & Time."),
				title=_("Invalid Schedule"),
			)

	def validate_request_on_save(self):
		"""The linked request must be usable, and its details must be present.

		The form fetches these when the request is chosen, but a record created
		over the API or by an import never runs that, so the same mapping is
		applied here. Only blank fields are filled - an authorised change made
		on the order is not undone.
		"""
		if not self.movement_order_request:
			return

		validate_request_is_usable(self.movement_order_request, for_order=self.name)

		if self.docstatus != 0:
			return

		for field, value in get_request_details(self.movement_order_request).items():
			if not self.meta.get_field(field) or not value:
				continue
			if not self.get(field):
				self.set(field, value)

	def set_driver_from_assignment(self):
		"""Section 4.8: fetched from the active assignment, or selected."""
		if self.driver or not (self.vehicle and self.departure_datetime):
			self.record_assignment_used()
			return

		from gdl_fleet_extension.gdl_fleet.doctype.driver_assignment.driver_assignment import (
			get_active_driver,
		)

		on_date = get_datetime(self.departure_datetime).date()
		self.driver = get_active_driver(self.vehicle, str(on_date))
		self.record_assignment_used()

	def record_assignment_used(self):
		"""Note which assignment justified this driver, for the audit trail."""
		if not (self.vehicle and self.driver and self.departure_datetime):
			return

		on_date = get_datetime(self.departure_datetime).date()
		self.driver_assignment = frappe.db.get_value(
			"Driver Assignment",
			{
				"vehicle": self.vehicle,
				"driver": self.driver,
				"docstatus": 1,
				"status": ("!=", "Cancelled"),
				"from_date": ("<=", str(on_date)),
			},
			"name",
			order_by="from_date desc",
		)

	# States in which no vehicle has been assigned yet. GDL: a requester gives
	# "date, return date, location and all", and "the approver will assign the
	# vehicle and confirm it" - so the field cannot be demanded before then.
	UNASSIGNED_STATES = ("Draft", "Pending Approval", "Pending Validation",
	                     "Pending Review", "Pending MTO/CEO", "Pending FAS",
	                     "Rejected", "Cancelled")

	def validate_vehicle_assigned(self):
		"""A vehicle by the time it is approved, not before.

		Vehicle used to be mandatory on the form, which left a requester
		unable to ask for a vehicle without naming one first.
		"""
		if self.vehicle:
			return
		if self.docstatus == 0 and self.status in self.UNASSIGNED_STATES:
			return

		frappe.throw(
			_("Assign a Vehicle before this order is approved."),
			title=_("No Vehicle Assigned"),
		)

	def validate_vehicle_available(self):
		if not self.vehicle:
			return

		status = frappe.db.get_value("Vehicle", self.vehicle, "vehicle_status")
		if status in UNAVAILABLE_VEHICLE_STATUSES:
			frappe.throw(
				_("Vehicle {0} is {1} and cannot be dispatched.").format(
					frappe.bold(self.vehicle), frappe.bold(status)
				),
				title=_("Vehicle Not Available"),
			)

	def validate_no_overlap(self):
		"""One vehicle cannot be on two movement orders at the same time."""
		if not (self.vehicle and self.departure_datetime and self.expected_return):
			return
		if self.docstatus == 2 or self.status in ("Cancelled", "Completed"):
			return

		frappe.db.get_value("Vehicle", self.vehicle, "name", for_update=True)

		clash = frappe.db.sql(
			"""
			select name, status, departure_datetime, expected_return
			from `tabMovement Order`
			where vehicle = %(vehicle)s
			  and name != %(name)s
			  and docstatus < 2
			  and status in %(statuses)s
			  and departure_datetime < %(expected_return)s
			  and coalesce(expected_return, departure_datetime) > %(departure_datetime)s
			limit 1
			""",
			{
				"vehicle": self.vehicle,
				"name": self.name or "",
				"statuses": OCCUPYING_STATUSES,
				"departure_datetime": self.departure_datetime,
				"expected_return": self.expected_return,
			},
			as_dict=True,
		)
		if clash:
			row = clash[0]
			frappe.throw(
				_("Vehicle {0} is already on Movement Order {1} ({2}) from {3} to {4}.").format(
					frappe.bold(self.vehicle), frappe.bold(row.name), row.status,
					frappe.format(row.departure_datetime, {"fieldtype": "Datetime"}),
					frappe.format(row.expected_return, {"fieldtype": "Datetime"}),
				),
				title=_("Vehicle Already Committed"),
			)

	def validate_driver_available(self):
		"""One driver cannot be out on two movement orders at once.

		GDL: "if the Driver is Assigned to another vehicle at the same time,
		it shouldnt show in the Driver selection."

		The dropdown is filtered by driver_query below, but a filter is only
		a convenience - the value can arrive from a request, from an older
		draft whose times have since moved, or from the API. This is the rule.
		"""
		if not (self.driver and self.departure_datetime and self.expected_return):
			return
		if self.docstatus == 2 or self.status in ("Cancelled", "Completed"):
			return

		clash = driver_clash(self.driver, self.departure_datetime,
		                     self.expected_return, exclude=self.name)
		if clash:
			frappe.throw(
				_("Driver {0} is already out on Movement Order {1} ({2}) with "
				  "{3}, from {4} to {5}.").format(
					frappe.bold(self.driver), frappe.bold(clash.name), clash.status,
					frappe.bold(clash.vehicle or _("another vehicle")),
					frappe.format(clash.departure_datetime, {"fieldtype": "Datetime"}),
					frappe.format(clash.expected_return, {"fieldtype": "Datetime"}),
				),
				title=_("Driver Already Committed"),
			)

	def sync_status(self):
		if self.docstatus == 2:
			self.status = "Cancelled"
		elif self.workflow_state:
			self.status = self.workflow_state
		elif not self.status:
			self.status = "Draft"


# ----------------------------------------------------------------------
def default_cost_center() -> str | None:
	"""The company's own default cost centre, or nothing."""
	company = (
		frappe.defaults.get_user_default("Company")
		or frappe.db.get_single_value("Global Defaults", "default_company")
	)
	if not company:
		return None
	return frappe.db.get_value("Company", company, "cost_center")


def designation_for_user(user: str | None) -> str | None:
	"""The designation on this user's Employee record, where they have one.

	Server-side only: record_approval and the print format are the callers,
	and neither needs an API route.
	"""
	if not user:
		return None
	employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not employee:
		return None
	return frappe.db.get_value("Employee", employee, "designation")


@frappe.whitelist()
def make_movement_order(source_name: str):
	"""Raise a Movement Order from an ACCEPTED Movement Order Request."""
	frappe.has_permission("Movement Order", "create", throw=True)
	validate_request_is_usable(source_name)

	order = frappe.new_doc("Movement Order")
	order.movement_order_request = source_name

	for field, value in get_request_details(source_name).items():
		docfield = order.meta.get_field(field)
		if not docfield:
			continue
		if docfield.fieldtype == "Table":
			order.set(field, [])
			for row in value or []:
				order.append(field, row)
		else:
			order.set(field, value)

	return order.as_dict()


@frappe.whitelist()
def get_movement_register(from_date=None, to_date=None, vehicle=None, driver=None,
                          department=None, status=None):
	"""Approved movements by vehicle, driver, department, destination and period."""
	frappe.has_permission("Movement Order", "read", throw=True)

	filters = {"docstatus": ("<", 2)}
	if vehicle:
		filters["vehicle"] = vehicle
	if driver:
		filters["driver"] = driver
	if department:
		filters["department"] = department
	if status:
		filters["status"] = status
	if from_date and to_date:
		filters["departure_datetime"] = ("between", [from_date, to_date])

	return frappe.get_all(
		"Movement Order",
		filters=filters,
		fields=("name", "movement_order_request", "vehicle", "driver", "department",
		        "requested_by", "departure_datetime", "expected_return", "purpose",
		        "from_location", "destination", "passenger_count", "status"),
		order_by="departure_datetime desc",
	)



def employee_for_user(user: str) -> str | None:
	"""The Employee behind a login, or None.

	GDL, 7 Dec 2026: "why Request by showing in driver login dont need that
	its automaticly fill that". A driver raising an order is the requester -
	there was nothing to ask them. Administrator has no Employee, and a user
	with two active records is not guessed at.
	"""
	if user in ("Administrator", "Guest"):
		return None

	names = frappe.get_all(
		"Employee",
		filters={"user_id": user, "status": "Active"},
		pluck="name",
		limit=2,
	)
	return names[0] if len(names) == 1 else None

# ---------------------------------------------------------------------------
# Movement Order Request -> Movement Order
#
# One mapping, used by both the "Create Movement Order" action and the form's
# own fetch when the request is chosen on an existing order. Two copies would
# drift apart.
#
# Allocation fields - vehicle and driver - are deliberately NOT in here. They
# are handled separately so an authorised change made on the order is not
# silently undone by re-selecting the request.
# ---------------------------------------------------------------------------
REQUEST_FIELD_MAP = {
	# The allocation the MTO made when they accepted the request. These two
	# belong in the map, not bolted on afterwards: an order can be started
	# EITHER from the request's "Create Movement Order" button OR by picking
	# the request on a blank order, and both paths read this map. With the
	# vehicle and driver set only in make_movement_order, the second path left
	# the two mandatory fields empty and the user had to retype the allocation
	# the manager had already made.
	"vehicle": "vehicle",
	"driver": "driver",
	"department": "department",
	"requested_by": "employee",
	"site": "site",
	"purpose": "purpose",
	"destination": "destination",
	"passenger_count": "passenger_count",
	"vehicle_type": "vehicle_type",
	"departure_datetime": "from_datetime",
	"expected_return": "to_datetime",
	# Carried over when the request was folded into the order's own form, so a
	# request raised before the change still hands everything across.
	"usage_type": "usage_type",
	"priority": "priority",
	"cost_center": "cost_center",
	"project": "project",
	"task": "task",
	"additional_stops": "additional_stops",
}

USABLE_REQUEST_STATUSES = ("Accepted",)


def get_request_details(request_name: str) -> dict:
	"""The fields a Movement Order takes from its request."""
	request = frappe.get_doc("Movement Order Request", request_name)
	values = {
		target: request.get(source)
		for target, source in REQUEST_FIELD_MAP.items()
	}
	# the request keeps the journey start in one of two fields
	values["from_location"] = request.get("from_location") or request.get("pickup_location")
	values["contact_details"] = request.get("contact_details") or _contact_from_requester(request)
	values["passengers"] = passengers_from_request(request)
	return values


def passengers_from_request(request) -> list[dict]:
	"""The named passengers the requester listed, ready to append to an order.

	Returned as plain dicts, not the request's own child rows: those carry the
	request's name and parentfield, and reusing them would re-parent the
	requester's rows onto the order instead of copying them.
	"""
	return [
		{
			"passenger_name": row.passenger_name,
			"employee": row.employee,
			"designation": row.designation,
			"contact_no": row.contact_no,
		}
		for row in (request.get("passengers") or [])
	]


def _contact_from_requester(request) -> str | None:
	"""Best available contact number for the person who asked."""
	if request.get("employee"):
		number = frappe.db.get_value(
			"Employee", request.employee, "cell_number"
		)
		if number:
			return number
	return None


def validate_request_is_usable(request_name: str, for_order: str | None = None):
	"""A Movement Order may only be built on an accepted request."""
	status = frappe.db.get_value("Movement Order Request", request_name, "status")
	docstatus = frappe.db.get_value("Movement Order Request", request_name, "docstatus")

	if docstatus == 2 or status == "Cancelled":
		frappe.throw(
			_("Movement Order Request {0} has been cancelled and cannot be used.")
			.format(frappe.bold(request_name)),
			title=_("Request Cancelled"),
		)

	if status not in USABLE_REQUEST_STATUSES:
		frappe.throw(
			_("Movement Order Request {0} is {1}. Only an Accepted request can be "
			  "turned into a Movement Order.").format(
				frappe.bold(request_name), frappe.bold(status or "Draft")
			),
			title=_("Request Not Accepted"),
		)

	clash = frappe.db.exists(
		"Movement Order",
		{"movement_order_request": request_name, "docstatus": ("<", 2),
		 "name": ("!=", for_order or "")},
	)
	if clash:
		frappe.throw(
			_("Movement Order {0} already exists for this request.").format(frappe.bold(clash)),
			title=_("Already Ordered"),
		)


@frappe.whitelist()
def fetch_request_details(movement_order_request: str) -> dict:
	"""Form-facing fetch when the request is chosen on an open order."""
	frappe.has_permission("Movement Order Request", "read", throw=True)
	validate_request_is_usable(movement_order_request)
	return get_request_details(movement_order_request)



def driver_clash(driver, departure, expected_return, exclude=None):
	"""The movement order that already has this driver over that window."""
	rows = frappe.db.sql(
		"""
		select name, status, vehicle, departure_datetime, expected_return
		from `tabMovement Order`
		where driver = %(driver)s
		  and name != %(name)s
		  and docstatus < 2
		  and status in %(statuses)s
		  and departure_datetime < %(expected_return)s
		  and coalesce(expected_return, departure_datetime) > %(departure_datetime)s
		limit 1
		""",
		{
			"driver": driver,
			"name": exclude or "",
			"statuses": OCCUPYING_STATUSES,
			"departure_datetime": departure,
			"expected_return": expected_return,
		},
		as_dict=True,
	)
	return rows[0] if rows else None


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def driver_query(doctype, txt, searchfield, start, page_len, filters):
	"""Drivers free over the window this order covers.

	A driver already out on another movement order for any part of it is left
	out of the list entirely, so nobody has to notice the clash themselves.
	With no window given yet, every driver is offered - there is nothing to
	judge against.
	"""
	filters = filters or {}
	departure = filters.get("departure_datetime")
	expected_return = filters.get("expected_return")
	exclude = filters.get("name") or ""

	conditions = ["(d.name like %(txt)s or d.full_name like %(txt)s)"]
	values = {"txt": f"%{txt or ''}%", "start": start, "page_len": page_len}

	if departure and expected_return:
		conditions.append("""
			d.name not in (
				select driver from `tabMovement Order`
				where driver is not null
				  and name != %(exclude)s
				  and docstatus < 2
				  and status in %(statuses)s
				  and departure_datetime < %(expected_return)s
				  and coalesce(expected_return, departure_datetime) > %(departure)s
			)""")
		values.update({"exclude": exclude, "statuses": OCCUPYING_STATUSES,
		               "departure": departure, "expected_return": expected_return})

	return frappe.db.sql(
		f"""
		select d.name, d.full_name
		from `tabDriver` d
		where {" and ".join(conditions)}
		order by d.full_name
		limit %(start)s, %(page_len)s
		""",
		values,
	)
