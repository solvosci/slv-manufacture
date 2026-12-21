# © 2026 Solvos Consultoría Informática (<http://www.solvos.es>)
# License LGPL-3 - See http://www.gnu.org/licenses/lgpl-3.0.html
{
    "name": "MRP Production Change Product",
    "summary": "Change the product of a manufacturing order to close using a wizard",
    "version": "15.0.1.0.0",
    "category": "Manufacturing/Manufacturing",
    "website": "https://github.com/solvosci/slv-manufacture",
    "author": "Solvos",
    "license": "LGPL-3",
    "depends": ["mrp"],
    "data": [
        "security/ir.model.access.csv",
        "wizards/mrp_production_change_product_views.xml",
        "views/mrp_production_views.xml",
    ],
    "installable": True,
}
