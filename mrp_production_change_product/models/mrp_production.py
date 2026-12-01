# © 2026 Solvos Consultoría Informática (<http://www.solvos.es>)
# License LGPL-3 - See http://www.gnu.org/licenses/lgpl-3.0.html
from odoo import _, models
from odoo.exceptions import UserError


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    def action_open_change_product_wizard(self):
        self.ensure_one()
        if self.state != "to_close":
            raise UserError(
                _("The product can only be changed for manufacturing orders in state 'To Close'.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("Change Product"),
            "res_model": "mrp.production.change.product",
            "view_mode": "form",
            "target": "new",
            "context": {"default_production_id": self.id},
        }
