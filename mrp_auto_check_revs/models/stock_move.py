# Copyright 2026 Solvos Consultoría Informática
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.tools import float_compare


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _is_reviewable_in_step(self, step):
        self.ensure_one()
        if step == 'pre_prod':
            return self.product_id.type == 'product'
        return True

    def _fill_consumption(self):
        self._action_assign()
        lines = self.move_line_ids.filtered(
            lambda l: l.state not in ('done', 'cancel') and l.qty_done < l.product_uom_qty
        )
        for line in lines:
            line.qty_done = line.product_uom_qty

    def _get_production_raw_moves(self):
        raw_moves = self.browse()
        visited = self.browse()
        pending = self
        while pending:
            visited |= pending
            dest_moves = pending.move_dest_ids - visited
            raw_moves |= dest_moves.filtered('raw_material_production_id')
            pending = dest_moves.filtered(lambda m: not m.raw_material_production_id)
        return raw_moves.filtered(lambda m: m.state not in ('done', 'cancel'))

    def _get_chain_origin_moves(self):
        """All the moves that feed these moves, following the chain backwards."""
        origin_moves = self.browse()
        pending = self
        while pending:
            pending = pending.move_orig_ids - origin_moves
            origin_moves |= pending
        return origin_moves

    def _is_fully_delivered_in_step(self, step):
        """Whether this component move has received its whole demand in the
        transfers of the step, partial deliveries and backorders included."""
        self.ensure_one()
        delivered = sum(
            move.product_uom._compute_quantity(move.quantity_done, self.product_uom)
            for move in self._get_chain_origin_moves()
            if move.state == 'done' and move.picking_id.mrp_step == step
        )
        return float_compare(
            delivered, self.product_uom_qty, precision_rounding=self.product_uom.rounding
        ) >= 0
