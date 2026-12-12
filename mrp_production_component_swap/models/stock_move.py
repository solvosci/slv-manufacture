# Copyright 2026 Solvos Consultoría Informática, S.L. (<https://www.solvos.es>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import Command, _, models
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = "stock.move"

    def action_open_component_swap(self):
        self.ensure_one()
        view = self.env.ref(
            "mrp_production_component_swap."
            "product_product_view_list_component_swap"
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Alternatives to %s", self.product_id.display_name),
            "res_model": "product.product",
            "view_mode": "list",
            "views": [(view.id, "list")],
            "target": "new",
            "domain": [("type", "=", "consu")],
            "context": {
                "search_default_categ_id": self.product_id.categ_id.id,
                "search_default_product_tmpl_id": self.product_id.product_tmpl_id.id,
                "location": self.location_id.id,
                "component_swap_move_id": self.id,
            },
        }

    def _substitute_component(self, product):
        self.ensure_one()
        self._do_unreserve()
        if self.move_line_ids:
            raise UserError(
                _(
                    "%s already has consumed quantities registered: "
                    "use Add instead.",
                    self.product_id.display_name,
                )
            )
        self.write({"product_id": product.id, "product_uom": self.product_uom.id})
        if self.state != "draft":
            self._action_assign()

    def _add_component(self, product):
        self.ensure_one()
        production = self.raw_material_production_id
        move_vals = production._get_move_raw_values(
            product, 0, product.uom_id, operation_id=self.operation_id.id
        )
        sequence = 0
        for move in production.move_raw_ids.sorted(lambda m: (m.sequence, m.id)):
            sequence += 1
            if move.sequence != sequence:
                move.sequence = sequence
            if move == self:
                sequence += 1
                move_vals["sequence"] = sequence
        production.write({"move_raw_ids": [Command.create(move_vals)]})
