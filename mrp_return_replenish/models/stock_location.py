# © 2026 Solvos Consultoría Informática (<http://www.solvos.es>)
# License LGPL-3 - See http://www.gnu.org/licenses/lgpl-3.0.html

from odoo import fields, models


class StockLocation(models.Model):
    _inherit = 'stock.location'

    replenish_on_return = fields.Boolean(
        string="Replenish on return here",
        help="When a component of a mrp.production is returned to this location, "
            "the returned quantity is replenished in the first transfer of the "
            "order route, and the following steps already done are generated "
            "again. The location is checked against the destination location of "
            "the return transfer, not against the final destination of each "
            "move. To select this location in the return wizard, also tick "
            "'Is a Return Location?'.",
    )
