// Copyright (c) 2026, GDL and contributors
//
// GDL: "when i select vehicle need driver and driver by employee automaticly
// fill up like onchange function" - "in all form.. do this".
//
// One rule, wherever a form carries both a Vehicle and a Driver: choosing the
// vehicle shows the driver assigned to it on that form's own date, and the
// Driver's Employee and Licence come with them on the forms that record those.
//
// The server fills the driver on save as well. This only makes it visible, and
// overridable, beforehand - a driver someone typed is never overwritten.

frappe.provide("gdl_fleet");

if (!gdl_fleet.driver_autofill_registered) {
	gdl_fleet.driver_autofill_registered = true;

	// Each form keeps its own idea of when the journey happens, so the
	// assignment is read for that date rather than for today.
	//
	// Vehicle Log calls its vehicle "license_plate" - it is hrms' field, a Link
	// to Vehicle that GDL relabelled. The handler this replaces watched a
	// "vehicle" field that does not exist there, so it never fired.
	const FORMS = {
		"Movement Order": { vehicle_field: "vehicle", date_fields: ["departure_datetime"] },
		"Movement Order Request": { vehicle_field: "vehicle", date_fields: ["required_date", "request_date"] },
		"POL Abstract": { vehicle_field: "vehicle", date_fields: ["period_from", "abstract_date"] },
		"Fleet Part Issue": { vehicle_field: "vehicle", date_fields: ["issue_date"] },
		"Vehicle Log": { vehicle_field: "license_plate", date_fields: ["date"] },
	};

	const on_date_of = (frm, cfg) => {
		for (const field of cfg.date_fields) {
			const value = frm.doc[field];
			if (value) return value.split(" ")[0];
		}
		return frappe.datetime.get_today();
	};

	gdl_fleet.fill_assigned_driver = function (frm, cfg) {
		if (!frm.doc[cfg.vehicle_field]) return;

		const vehicle = frm.doc[cfg.vehicle_field];
		const on_date = on_date_of(frm, cfg);

		// Only the driver this function put there is reconsidered when the
		// vehicle or the date moves. Anyone else's choice stands.
		const filled = frm.__gdl_assigned_driver;
		if (frm.doc.driver && !(filled && filled.driver === frm.doc.driver)) return;
		if (filled && filled.vehicle === vehicle && filled.on_date === on_date) return;

		frappe.call({
			method: "gdl_fleet_extension.gdl_fleet.doctype.driver_assignment.driver_assignment.get_active_driver",
			args: { vehicle, on_date },
		}).then((r) => {
			// A slow reply must not land on a form that has moved on.
			if (frm.doc[cfg.vehicle_field] !== vehicle || on_date_of(frm, cfg) !== on_date) return;

			const driver = r.message || null;
			frm.__gdl_assigned_driver = driver ? { driver, vehicle, on_date } : null;
			if (driver === frm.doc.driver) return;

			// Setting the Driver pulls the Driver's Employee and Licence with
			// it, on the forms that carry those as fetch_from fields.
			frm.set_value("driver", driver);

			const when = frappe.datetime.str_to_user(on_date);
			if (driver) {
				frappe.show_alert({
					message: __("Driver {0} is assigned to {1} on {2}. Change it if somebody else is going.",
						[driver, vehicle, when]),
					indicator: "blue",
				});
				show_driver_details(frm);
			} else {
				frappe.show_alert({
					message: __("No driver is assigned to {0} on {1}. Pick one by hand.", [vehicle, when]),
					indicator: "orange",
				});
			}
		});
	};

	// The Driver's Employee and Licence usually sit in a collapsed section.
	// Open it, so what was filled in is seen rather than taken on trust.
	function show_driver_details(frm) {
		const field = frm.fields_dict && frm.fields_dict.driver_employee;
		const section = field && field.section;
		if (section && section.collapse) section.collapse(false);
	}

	Object.entries(FORMS).forEach(([doctype, cfg]) => {
		const handlers = {};
		handlers[cfg.vehicle_field] = (frm) => gdl_fleet.fill_assigned_driver(frm, cfg);
		cfg.date_fields.forEach((field) => {
			handlers[field] = (frm) => gdl_fleet.fill_assigned_driver(frm, cfg);
		});
		frappe.ui.form.on(doctype, handlers);
	});
}
