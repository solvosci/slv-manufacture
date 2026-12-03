# Copyright 2026 Solvos Consultoría Informática, S.L. (<https://www.solvos.es>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _get_component_swap_move(self):
        return self.env["stock.move"].browse(
            self.env.context["component_swap_move_id"]
        )

    def action_substitute_production_component(self):
        self._get_component_swap_move()._substitute_component(self)
        return {"type": "ir.actions.act_window_close"}

    def action_add_production_component(self):
        self._get_component_swap_move()._add_component(self)
        return {"type": "ir.actions.act_window_close"}
