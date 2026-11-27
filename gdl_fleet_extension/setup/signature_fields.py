# Copyright (c) 2026, GDL and contributors
"""Where an approver's signature image lives.

GDL asked the Movement Order print to carry the approver's name, designation
and electronic signature. Name and designation are already on record - the
Employee has both. The signature image had nowhere to live, so one field is
added to the Employee, filled once per person who approves anything.

On the Employee rather than the User because designation is there too, so the
print reads one record, and because HR already maintain employees.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from gdl_fleet_extension.setup.vehicle_fields import GDL_MODULE

SIGNATURE_CUSTOM_FIELDS = {
	"Employee": [
		{
			"fieldname": "gdl_signature",
			"label": "Signature",
			"fieldtype": "Attach Image",
			"insert_after": "image",
			"description": "Scanned or drawn signature, printed on documents "
			               "this employee approves. Leave blank to print a "
			               "blank signature line instead.",
		},
	]
}


def setup_signature_fields():
	fields = {
		doctype: [dict(df, module=GDL_MODULE) for df in dfs]
		for doctype, dfs in SIGNATURE_CUSTOM_FIELDS.items()
	}
	create_custom_fields(fields, ignore_validate=True, update=True)
	frappe.clear_cache(doctype="Employee")
