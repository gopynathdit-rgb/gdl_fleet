// Copyright (c) 2026, GDL and contributors
//
// GDL: "Assign user if employee is selected."
//
// The server does this too (overrides/driver.py), which is what makes it work
// in the quick entry dialog. This handler is so the login appears the moment
// the employee is chosen on the full form, rather than after a save.

frappe.ui.form.on("Driver", {
	employee(frm) {
		if (!frm.doc.employee || frm.doc.user) return;

		const employee = frm.doc.employee;
		frappe.db.get_value("Employee", employee, "user_id").then((r) => {
			// A slow reply must not land on a form that has moved on.
			if (frm.doc.employee !== employee || frm.doc.user) return;
			if (r && r.message && r.message.user_id) {
				frm.set_value("user", r.message.user_id);
			}
		});
	},
});
