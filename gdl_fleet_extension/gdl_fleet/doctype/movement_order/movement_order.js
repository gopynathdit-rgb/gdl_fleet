// Copyright (c) 2026, GDL and contributors

frappe.ui.form.on("Movement Order", {
	setup(frm) {
		// Only drivers free over this order's window. GDL: "if the Driver is
		// Assigned to another vehicle at the same time, it shouldnt show in
		// the Driver selection."
		//
		// The times go with the query, so the list narrows as soon as they
		// are set and widens again if they move. The server applies the same
		// rule on save - a filtered list is a convenience, not the guard.
		// GDL: "available vehicles should be filtered according to the
		// selected location/site." The same rules the Check Availability
		// button applies - free over this order's window, and at a location
		// this user draws on. The Required Vehicle Type is deliberately NOT
		// imposed here: GDL want to "select others also", so the type says
		// what was wanted, not what may be taken.
		frm.set_query("vehicle", () => ({
			query: "gdl_fleet_extension.gdl_fleet.doctype.movement_order_request.movement_order_request.assignable_vehicle_query",
			filters: {
				from_datetime: frm.doc.departure_datetime,
				to_datetime: frm.doc.expected_return,
				site: frm.doc.site,
				exclude_order: frm.doc.name,
			},
		}));

		frm.set_query("driver", () => ({
			query: "gdl_fleet_extension.gdl_fleet.doctype.movement_order.movement_order.driver_query",
			filters: {
				departure_datetime: frm.doc.departure_datetime,
				expected_return: frm.doc.expected_return,
				name: frm.doc.name,
			},
		}));
	},

	movement_order_request(frm) {
		// Selecting the request fills in everything already captured on it, so
		// the same information is not keyed twice. Vehicle and driver are left
		// alone: an authorised allocation on the order must not be undone by
		// re-selecting the request.
		if (!frm.doc.movement_order_request) return;

		frappe.call({
			method: "gdl_fleet_extension.gdl_fleet.doctype.movement_order.movement_order.fetch_request_details",
			args: { movement_order_request: frm.doc.movement_order_request },
			callback(r) {
				if (!r.message) return;
				Object.entries(r.message).forEach(([field, value]) => {
					const docfield = frm.fields_dict[field];
					if (!value || !docfield) return;
					if (docfield.df.fieldtype === "Table") {
						// set_value does not reliably replace grid rows, so the
						// table is cleared and rebuilt row by row.
						frm.clear_table(field);
						value.forEach((row) => frm.add_child(field, row));
						frm.refresh_field(field);
					} else {
						frm.set_value(field, value);
					}
				});
				frappe.show_alert({
					message: __("Details carried over from {0}.", [frm.doc.movement_order_request]),
					indicator: "green",
				});
			},
			error() {
				// validate_request_is_usable already explained why; clear the
				// link so the order is not left pointing at a request it may
				// not use.
				frm.set_value("movement_order_request", null);
			},
		});
	},

	refresh(frm) {
		// Nothing to choose once the order is submitted and travelling, and
		// nothing to choose for a requester either: the vehicle is the
		// approver's to assign, so the button follows that same permission.
		// get_perm takes the right as its second argument. Called with the
		// level alone it returns nothing, which hid the button from everybody,
		// approvers included.
		const may_assign = frm.get_perm(1, "write");
		frm.toggle_display("check_availability", frm.doc.docstatus === 0 && !!may_assign);

		// A requester asks for the journey, not for a vehicle of their own
		// choosing. The fields the approver fills stay off their form until
		// there is something in them - once the approver has assigned, they
		// appear, so the requester sees what they were given.
		toggle_assigned_fields(frm, may_assign);
	},

	check_availability(frm) {
		if (!frm.doc.departure_datetime || !frm.doc.expected_return) {
			frappe.msgprint(__("Enter the Departure Date & Time and the Expected Return first."));
			return;
		}

		frappe.call({
			method: "gdl_fleet_extension.gdl_fleet.doctype.movement_order_request.movement_order_request.get_available_vehicles",
			args: {
				from_datetime: frm.doc.departure_datetime,
				to_datetime: frm.doc.expected_return,
				site: frm.doc.site,
				exclude_order: frm.doc.name,
				// Every free vehicle, not only the type asked for - the type
				// orders the list rather than cutting it down.
				vehicle_type: null,
			},
			callback(r) {
				// The field is the place the answer lands, so it opens with
				// the answer and not before it.
				frm.__gdl_availability_checked = true;
				toggle_assigned_fields(frm, frm.get_perm(1, "write"));
				show_available_vehicles(frm, r.message || []);
			},
		});
	},

	vehicle(frm) {
		// GDL, 7 Dec 2026: "When we select the Vehicle, is there a logic to
		// get the Odometer here, or we need to fill manually?" - the Vehicle
		// carries last_odometer, kept up to date by every Vehicle Log, so the
		// reading is already known and nobody should be typing it twice.
		//
		// Only ever fills a blank. An Int field reads 0 when empty, and a
		// reading somebody has typed is never overwritten by this.
		if (!frm.doc.vehicle || frm.doc.departure_odometer) return;

		frappe.db.get_value("Vehicle", frm.doc.vehicle, "last_odometer")
			.then((r) => {
				const reading = r && r.message && r.message.last_odometer;
				if (reading && !frm.doc.departure_odometer) {
					frm.set_value("departure_odometer", reading);
				}
			});
	},

	driver(frm) {
		if (!frm.doc.driver) return;
		frappe.db.get_value("Driver", frm.doc.driver, "employee").then((r) => {
			if (r && r.message && !r.message.employee) {
				frappe.show_alert({
					message: __("Driver {0} has no Employee on their Driver record.",
						[frm.doc.driver]),
					indicator: "orange",
				});
			}
		});
	},
});

/* The vehicle is chosen out of what Check Availability offers, so the field
   waits for that list. An order that already carries one shows it to
   everybody, requesters included - that is how they learn what they got. */
function toggle_assigned_fields(frm, may_assign) {
	frm.toggle_display(
		"vehicle",
		!!frm.doc.vehicle || (!!may_assign && !!frm.__gdl_availability_checked));
	frm.toggle_display("driver", !!may_assign || !!frm.doc.driver);
}

function show_available_vehicles(frm, rows) {
	const where = frm.doc.site || __("any location");
	if (!rows.length) {
		frappe.msgprint({
			title: __("No Vehicles Available"),
			message: __("No vehicle is free at {0} between {1} and {2}.", [
				where,
				frappe.datetime.str_to_user(frm.doc.departure_datetime),
				frappe.datetime.str_to_user(frm.doc.expected_return),
			]),
			indicator: "orange",
		});
		return;
	}

	// GDL: "Even if its selected, all the vehicles show ... Could select
	// others also". So the asked-for type is not hidden behind a filter - the
	// vehicles that match it come first and are marked, and the rest follow
	// under their own heading, ready to be taken.
	const wanted = frm.doc.vehicle_type;
	const matching = wanted ? rows.filter((v) => v.vehicle_type === wanted) : rows;
	const others = wanted ? rows.filter((v) => v.vehicle_type !== wanted) : [];

	const row_html = (v) => `<tr data-vehicle="${frappe.utils.escape_html(v.name)}" style="cursor:pointer">
		<td>${frappe.utils.escape_html(v.gdl_vehicle_id || "")}</td>
		<td>${frappe.utils.escape_html(v.name)}</td>
		<td>${frappe.utils.escape_html(v.vehicle_type || "")}</td>
		<td>${frappe.utils.escape_html([v.make, v.model].filter(Boolean).join(" "))}</td>
		<td>${frappe.utils.escape_html(v.site || "")}</td>
		<td><button class="btn btn-xs btn-default">${__("Assign")}</button></td></tr>`;

	const heading = (text) =>
		`<tr><td colspan="6" class="text-muted" style="background:var(--control-bg)">${text}</td></tr>`;

	let body = "";
	if (wanted && matching.length) body += heading(__("Required type: {0}", [wanted]));
	body += matching.map(row_html).join("");
	if (others.length) {
		body += heading(__("Other types free at the same time"));
		body += others.map(row_html).join("");
	}

	const dialog = frappe.msgprint({
		title: __("Available Vehicles"),
		message: `<p class="text-muted">${__("Free at {0}. Click a row to assign it.", [where])}</p>
			<table class="table table-bordered gdl-available-vehicles">
			<thead><tr>
				<th>${__("Vehicle ID")}</th><th>${__("Registration")}</th>
				<th>${__("Type")}</th><th>${__("Make / Model")}</th><th>${__("Location")}</th>
				<th></th>
			</tr></thead><tbody>${body}</tbody></table>`,
		indicator: "green",
	});

	dialog.$wrapper.on("click", "tr[data-vehicle]", function () {
		const vehicle = $(this).attr("data-vehicle");
		frm.set_value("vehicle", vehicle);
		dialog.hide();
		frappe.show_alert({
			message: __("Assigned {0}.", [vehicle]),
			indicator: "green",
		});
	});
}
