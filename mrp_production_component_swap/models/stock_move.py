# Copyright 2026 Solvos Consultoría Informática, S.L. (<https://www.solvos.es>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = "stock.move"

    component_swap_show_lots = fields.Boolean(
        compute="_compute_component_swap_show_lots",
    )

    @api.depends("move_dest_ids.raw_material_production_id")
    def _compute_component_swap_show_lots(self):
        for move in self:
            move.component_swap_show_lots = bool(
                move.move_dest_ids.raw_material_production_id
            )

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
                "warehouse_id": self.location_id.warehouse_id.id,
                "component_swap_move_id": self.id,
                "component_swap_hide_substitute": bool(self.move_orig_ids),
            },
        }

    def action_open_component_lot_swap(self):
        self.ensure_one()
        view = self.env.ref(
            "mrp_production_component_swap.stock_quant_view_list_component_lot_swap"
        )
        quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product_id.id),
                ("location_id", "child_of", self.location_id.id),
                ("on_hand", "=", True),
                ("quantity", ">", 0),
            ]
        )
        reserved_here = {(ml.location_id, ml.lot_id) for ml in self.move_line_ids}
        quants = quants.filtered(
            lambda q: q.product_uom_id.compare(q.available_quantity, 0) > 0
            or (q.location_id, q.lot_id) in reserved_here
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Lots of %s", self.product_id.display_name),
            "res_model": "stock.quant",
            "view_mode": "list",
            "views": [(view.id, "list")],
            "target": "new",
            "domain": [("id", "in", quants.ids)],
            "context": {"component_swap_move_id": self.id},
        }

    def _use_lot(self, quant):
        self.ensure_one()
        self._do_unreserve()
        need = self.product_qty - sum(self.move_line_ids.mapped("quantity_product_uom"))
        self._update_reserved_quantity(
            need,
            quant.location_id,
            lot_id=quant.lot_id,
            package_id=quant.package_id,
            owner_id=quant.owner_id,
        )
        self._recompute_state()

    def _add_lot(self, quant):
        self.ensure_one()
        if self.move_line_ids.filtered(
            lambda ml: (ml.location_id, ml.lot_id) == (quant.location_id, quant.lot_id)
        ):
            return
        self.env["stock.move.line"].create(
            self._prepare_move_line_vals(reserved_quant=quant)
        )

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
