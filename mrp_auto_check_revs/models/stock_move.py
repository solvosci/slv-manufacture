# Copyright 2026 Solvos Consultoría Informática
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.tools import float_compare, float_is_zero


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _is_reviewable_in_step(self, step):
        self.ensure_one()
        if step == 'pre_prod':
            return self.product_id.type == 'product'
        return True

    def _reset_review_checks(self, review_fields):
        vals = {field: False for field in review_fields if field in self._fields}
        if vals:
            self.write(vals)

    def _sync_consumption(self):
        """Make the consumption of the component moves equal to what is reserved in
        their source location: up after a delivery, down after a return, keeping
        only the lots and serial numbers that remain."""
        self._action_assign()
        for line in self.move_line_ids.filtered(lambda l: l.state not in ('done', 'cancel')):
            rounding = line.product_uom_id.rounding
            if float_is_zero(line.product_uom_qty, precision_rounding=rounding):
                line.unlink()
            elif float_compare(line.qty_done, line.product_uom_qty, precision_rounding=rounding) != 0:
                line.qty_done = line.product_uom_qty

    def _get_returned_chain_roots(self):
        """The original move of each move: itself if it is not a return, or the
        first move of the chain of returns and re-sends it comes from."""
        roots = self.browse()
        for move in self:
            while move.origin_returned_move_id:
                move = move.origin_returned_move_id
            roots |= move
        return roots

    def _get_all_sibling_raw_moves(self):
        siblings = self.browse()
        for move in self:
            siblings |= move._get_sibling_raw_moves()
        return siblings

    def _get_production_raw_moves(self):
        """Follow move_dest_ids forward to reach the MO raw material moves."""
        raw_moves = self.browse()
        visited = self.browse()
        pending = self
        while pending:
            visited |= pending
            dest_moves = pending.move_dest_ids - visited
            raw_moves |= dest_moves.filtered('raw_material_production_id')
            pending = dest_moves.filtered(lambda m: not m.raw_material_production_id)
        return raw_moves.filtered(lambda m: m.state not in ('done', 'cancel'))

    def _get_sibling_raw_moves(self):
        """Return all non-cancelled raw moves for the same MO and product,
        so split raw moves from partial deliveries are checked together."""
        self.ensure_one()
        if not self.raw_material_production_id:
            return self
        return self.raw_material_production_id.move_raw_ids.filtered(
            lambda m: m.product_id == self.product_id and m.state != 'cancel'
        )

    def _get_chain_origin_moves(self):
        """All the moves that feed these moves, following the chain backwards."""
        origin_moves = self.browse()
        pending = self
        while pending:
            pending = pending.move_orig_ids - origin_moves
            origin_moves |= pending
        return origin_moves

    def _get_net_quantity_done(self):
        """Quantity done of the move minus returns (recursive for re-sends)."""
        self.ensure_one()
        net = self.quantity_done
        for returned in self.returned_move_ids.filtered(lambda m: m.state == 'done'):
            net -= returned.product_uom._compute_quantity(
                returned._get_net_quantity_done(), self.product_uom
            )
        return net

    def _is_fully_delivered_in_step(self, step):
        """Whether the total demand of this component in the MO has been net
        delivered in the given step, accounting for split moves and returns."""
        self.ensure_one()
        siblings = self._get_sibling_raw_moves()
        total_demand = sum(
            m.product_uom._compute_quantity(m.product_uom_qty, self.product_uom)
            for m in siblings
        )
        origin_moves = siblings._get_chain_origin_moves().filtered(
            lambda m: m.state == 'done'
            and m.picking_id.mrp_step == step
            and not m.origin_returned_move_id
        )
        delivered = sum(
            m.product_uom._compute_quantity(m._get_net_quantity_done(), self.product_uom)
            for m in origin_moves
        )
        return float_compare(
            delivered, total_demand, precision_rounding=self.product_uom.rounding
        ) >= 0
