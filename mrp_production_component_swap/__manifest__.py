# Copyright 2026 Solvos Consultoría Informática, S.L. (<https://www.solvos.es>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "MRP Production Component Swap",
    "version": "19.0.1.0.0",
    "category": "Manufacturing/Manufacturing",
    "summary": "Substitute or add manufacturing order components picking them "
    "from a list of products of the same category.",
    "author": "Solvos",
    "license": "LGPL-3",
    "depends": ["mrp"],
    "data": [
        "views/product_product_views.xml",
        "views/stock_quant_views.xml",
        "views/mrp_production_views.xml",
        "views/stock_picking_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
