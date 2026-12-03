// Copyright (c) 2026, GDL and contributors
//
// GDL, on a new Vehicle Log: "Driver is not showing and in Employee, it should
// show all employee". The Driver half is in driver_autofill.js now, which does
// the same on every form carrying a Vehicle and a Driver; this file keeps the
// Employee half.

frappe.ui.form.on("Vehicle Log", {
	setup(frm) {
		// HRMS sets this query in its own vehicle_log.js:
		//
		//     frm.set_query("employee", () => ({ filters: { status: "Active" } }))
		//
		// which is why the list said 'Filtered by: Status equals "Active"'.
		// GDL want every employee - a journey can belong to somebody who has
		// since left, and the log is a record of what happened. Ours runs
		// after theirs, so this replaces it.
		frm.set_query("employee", () => ({}));
	},
});
