# © 2026 Solvos Consultoría Informática (<http://www.solvos.es>)
# License LGPL-3 - See http://www.gnu.org/licenses/lgpl-3.0.html
{
    "name": "MRP Productions - Replenish components on return",
    "summary": """
        Replenishes the first transfer of the manufacturing route when
        components are returned to a review location. The location is checked
        on the return transfer, not on each move
    """,
    "author": "Solvos",
    "license": "LGPL-3",
    "version": "15.0.1.0.0",
    "category": "Manufacturing",
    "website": "https://github.com/solvosci/slv-manufacture",
    "depends": ["mrp"],
    "data": [
        "views/stock_location_views.xml",
    ],
}