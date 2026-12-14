# Copyright 2026 Solvos Consultoría Informática, S.L. (<https://www.solvos.es>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models


class StockQuant(models.Model):
    _inherit = "stock.quant"

    def _get_component_swap_move(self):
        return self.env["stock.move"].browse(
            self.env.context["component_swap_move_id"]
        )

    def action_use_production_component_lot(self):
        self._get_component_swap_move()._use_lot(self)
        return {"type": "ir.actions.act_window_close"}

    def action_add_production_component_lot(self):
        move = self._get_component_swap_move()
        move._add_lot(self)
        return move.action_show_details()
